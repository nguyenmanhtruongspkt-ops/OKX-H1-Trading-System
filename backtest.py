"""V1.3.2 audited, offline OHLCV research backtest. No orders or Telegram."""
import argparse, csv, json
from pathlib import Path
import pandas as pd
from strategies import s1, s2, s3

COLS = ['ts','open','high','low','close','volume']
HOUR=3600000

def load(path,step):
    d=pd.read_csv(path)
    if not set(COLS).issubset(d):raise ValueError('Missing OHLCV columns: '+str(path))
    d=d[COLS].copy()
    for c in COLS:d[c]=pd.to_numeric(d[c],errors='raise')
    d=d.sort_values('ts').reset_index(drop=True)
    if d.empty or d.isna().any().any() or d.ts.duplicated().any():raise ValueError('Missing, NaN or duplicate data')
    if not (d.ts.diff().dropna()==step).all():raise ValueError('Noncontiguous candles')
    if (d[['open','high','low','close']]<=0).any().any() or (d.volume<0).any():raise ValueError('Invalid prices/volume')
    if ((d.high<d[['open','close','low']].max(axis=1)) | (d.low>d[['open','close','high']].min(axis=1))).any():raise ValueError('Inconsistent OHLC')
    return d

def eligible_indices(h,m=None,start=250,aligned=False):
    indices=[]
    for i in range(start,len(h)-1):
        if aligned:
            if m is None:continue
            day=pd.to_datetime(int(h.ts.iloc[i]),unit='ms',utc=True).floor('D')
            prior=day-pd.Timedelta(days=1)
            dates=pd.to_datetime(m.ts,unit='ms',utc=True).dt.floor('D')
            # Require full previous UTC day before permitting ANY strategy in aligned evaluation.
            if (dates==prior).sum()!=288:continue
        indices.append(i)
    return indices

def detect(h,m=None,aligned=False):
    out=[]
    for i in eligible_indices(h,m,aligned=aligned):
        hist=h.iloc[:i+1]
        for name,fn in [('S1',s1),('S2',s2)]:
            found,_=fn(hist)
            for s in found:out.append(dict(s,signal_index=i))
        if m is not None:
            available=m[m.ts+300000<=int(h.ts.iloc[i])+HOUR]
            found,_,_=s3(hist,available)
            for s in found:out.append(dict(s,signal_index=i))
    return out

def simulate(h,signals,fee_bps=5,slip_bps=2,max_hold=24,initial_equity=350,risk_fraction=.005):
    if fee_bps<0 or slip_bps<0 or max_hold<1 or initial_equity<=0 or not 0<risk_fraction<=1:raise ValueError('Bad simulation parameters')
    trades=[];busy={}; risk_cash=initial_equity*risk_fraction
    for s in sorted(signals,key=lambda x:(x['signal_index'],x['strategy'],x['setup'])):
        i=int(s['signal_index']); name=s['strategy'];side=1 if s['direction']=='LONG' else -1
        if busy.get(name,-1)>=i+1 or i+1>=len(h):continue
        entry_open=float(h.open.iloc[i+1]);entry=entry_open*(1+side*slip_bps/10000)
        stop=float(s['stop_loss']);target=float(s['take_profit'])
        if not (stop<entry<target if side==1 else target<entry<stop):continue
        qty=risk_cash/abs(entry-stop)
        reason=None;price=None;exit_i=None
        for j in range(i+1,min(len(h),i+1+max_hold)):
            bar=h.iloc[j];o=float(bar.open);hi=float(bar.high);lo=float(bar.low)
            # Opening gaps: fill at worse of stop and open, plus adverse slippage.
            gap_stop=(o<=stop if side==1 else o>=stop)
            gap_tp=(o>=target if side==1 else o<=target)
            if gap_stop:
                price=o*(1-side*slip_bps/10000);reason='SL_GAP';exit_i=j;break
            if gap_tp:
                price=target*(1-side*slip_bps/10000);reason='TP_GAP_CAPPED';exit_i=j;break
            hit_stop=(lo<=stop if side==1 else hi>=stop)
            hit_tp=(hi>=target if side==1 else lo<=target)
            if hit_stop:
                price=stop*(1-side*slip_bps/10000);reason='SL_BOTH' if hit_tp else 'SL';exit_i=j;break
            if hit_tp:
                price=target*(1-side*slip_bps/10000);reason='TP';exit_i=j;break
        if reason is None:
            if i+max_hold>=len(h):
                # Do not treat an incomplete future horizon as a completed trade.
                continue
            exit_i=i+max_hold
            price=float(h.close.iloc[exit_i])*(1-side*slip_bps/10000);reason='TIME'
        fees=(entry+price)*qty*fee_bps/10000
        gross=(price-entry)*side*qty;net=gross-fees
        trades.append({'strategy':name,'setup':s['setup'],'direction':s['direction'],
            'signal_ts':int(s['candle_ts']),'entry_ts':int(h.ts.iloc[i+1]),'exit_ts':int(h.ts.iloc[exit_i]),
            'entry':entry,'exit':price,'sl':stop,'tp':target,'quantity_base_proxy':qty,'reason':reason,
            'gross_usdt':gross,'fees_usdt':fees,'funding_usdt':None,'net_usdt_ex_funding':net,'net_r_ex_funding':net/risk_cash})
        busy[name]=exit_i
    return trades

def metrics(trades):
    if not trades:return {'trades':0,'win_rate':None,'profit_factor':None,'expectancy_r':None,'max_drawdown_r':None,'net_r':0}
    r=[x['net_r_ex_funding'] for x in trades]
    pos=sum(v for v in r if v>0);neg=-sum(v for v in r if v<0)
    peak=0;equity=0;dd=0
    for v in r:
        equity+=v;peak=max(peak,equity);dd=max(dd,peak-equity)
    return {'trades':len(r),'win_rate':sum(v>0 for v in r)/len(r),'profit_factor':pos/neg if neg else None,
        'expectancy_r':sum(r)/len(r),'max_drawdown_r':dd,'net_r':sum(r)}

def run(h,m,out,fee_bps=5,slip_bps=2,max_hold=24,train_fraction=.7,aligned=True):
    if not .5<=train_fraction<1:raise ValueError('Invalid split')
    indices=eligible_indices(h,m,aligned=aligned)
    if not indices:raise ValueError('No eligible evaluation window: provide M5 covering full prior UTC days, or disable aligned mode')
    signals=detect(h,m,aligned=aligned)
    trades=simulate(h,signals,fee_bps,slip_bps,max_hold)
    split_ts=int(h.ts.iloc[indices[int(len(indices)*train_fraction)]])
    report={}
    for name in ['S1','S2','S3']:
        subset=[t for t in trades if t['strategy']==name]
        report[name]={'in_sample':metrics([t for t in subset if t['signal_ts']<split_ts]),
                      'out_of_sample':metrics([t for t in subset if t['signal_ts']>=split_ts])}
    result={'status':'RESEARCH_ONLY_NOT_VALIDATED','data':{'h1_bars':len(h),'m5_bars':0 if m is None else len(m),
        'eligible_h1_closes':len(indices),'evaluation_start_ts':int(h.ts.iloc[indices[0]]),'evaluation_end_ts':int(h.ts.iloc[indices[-1]]),'split_ts':split_ts},
        'assumptions':{'aligned_s1_s2_s3_window':aligned,'fee_bps_each_side':fee_bps,'slippage_bps_each_side':slip_bps,
        'funding':'NOT INCLUDED','contract_lot_tick_rounding':'NOT INCLUDED','liquidation':'NOT INCLUDED',
        'entry':'next bar open','gap_stop':'worse opening price','same_bar_stop_target':'stop first',
        'max_hold_bars':max_hold,'initial_capital_usdt':350,'risk_per_trade_fraction':.005,
        'risk_basis':'fixed initial capital; one position per strategy, not portfolio netting'},'strategies':report}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    with (out/'trades.csv').open('w',newline='') as f:
        if trades:
            w=csv.DictWriter(f,fieldnames=list(trades[0]));w.writeheader();w.writerows(trades)
        else:f.write('strategy,setup,direction,signal_ts,entry_ts,exit_ts,net_r_ex_funding\n')
    (out/'backtest_report.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print(json.dumps({'trades':len(trades),'eligible_h1_closes':len(indices),'output':str(out)}))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--h1',required=True);p.add_argument('--m5');p.add_argument('--output',default='output/backtest')
    p.add_argument('--fee-bps',type=float,default=5);p.add_argument('--slippage-bps',type=float,default=2)
    p.add_argument('--max-hold',type=int,default=24);p.add_argument('--train-fraction',type=float,default=.7)
    p.add_argument('--unaligned',action='store_true',help='Research only: S1/S2 full H1 history; not comparable with S3')
    a=p.parse_args();run(load(a.h1,HOUR),load(a.m5,300000) if a.m5 else None,a.output,a.fee_bps,a.slippage_bps,a.max_hold,a.train_fraction,not a.unaligned)
