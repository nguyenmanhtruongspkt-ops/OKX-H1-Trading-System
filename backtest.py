"""Offline, chronological research backtest. No Telegram, no orders.
Run: python backtest.py --h1 data/BTC-USDT-SWAP_H1.csv --m5 data/BTC-USDT-SWAP_5m.csv
Requires existing strategies.py from V1.2.1 (s1, s2, s3).
"""
import argparse,csv,json,math
from pathlib import Path
import pandas as pd
from strategies import s1,s2,s3

COLS=['ts','open','high','low','close','volume']
def load(path,step):
    d=pd.read_csv(path)
    if not set(COLS).issubset(d.columns):raise ValueError(f'{path}: missing columns')
    d=d[COLS].copy()
    for c in COLS:d[c]=pd.to_numeric(d[c],errors='raise')
    if d.isna().any().any():raise ValueError('NaN data')
    d=d.sort_values('ts').reset_index(drop=True)
    if d.ts.duplicated().any() or not (d.ts.diff().dropna()==step).all():raise ValueError('Non-contiguous/duplicate candles')
    if (d.low>d.high).any() or (d.volume<0).any() or ((d[['open','high','low','close']]<=0).any().any()):raise ValueError('Invalid OHLCV')
    if (d.open>d.high).any() or (d.open<d.low).any() or (d.close>d.high).any() or (d.close<d.low).any():raise ValueError('OHLC inconsistency')
    return d

def detect(h,m=None,start=250):
    out=[]
    for i in range(start,len(h)-1):
        history=h.iloc[:i+1].copy() # all data available at candle i close
        for strategy,fn in [('S1',s1),('S2',s2)]:
            found,_=fn(history)
            for s in found:out.append(dict(s,symbol='RESEARCH',signal_index=i))
        if m is not None:
            cutoff=int(h.ts.iloc[i])+3600000
            # Only completed M5 bars at or before H1 close.
            available=m[m.ts+300000<=cutoff]
            found,_,_=s3(history,available)
            for s in found:out.append(dict(s,symbol='RESEARCH',signal_index=i))
    return out

def simulate(h,signals,fee_bps=5,slip_bps=2,max_hold=24,risk_fraction=.005,initial_equity=350):
    if any(v<0 for v in [fee_bps,slip_bps]) or not (0<risk_fraction<=1) or initial_equity<=0 or max_hold<1:raise ValueError('Invalid assumptions')
    trades=[];equity=initial_equity
    # One open simulated position at a time per strategy/symbol. Different strategies are independent.
    occupied={}
    for s in sorted(signals,key=lambda x:(x['signal_index'],x['strategy'],x['setup'])):
        i=s['signal_index'];strategy=s['strategy']; side=1 if s['direction']=='LONG' else -1
        if occupied.get(strategy,-1)>=i:continue
        if i+1>=len(h):continue
        # Enter at next bar open, apply adverse slippage. Never assume fill at historical signal close.
        raw=float(h.open.iloc[i+1]);entry=raw*(1+side*slip_bps/10000)
        sl=float(s['stop_loss']);tp=float(s['take_profit'])
        if not (sl<entry<tp if side==1 else tp<entry<sl):continue
        distance=abs(entry-sl);risk_cash=initial_equity*risk_fraction
        qty=risk_cash/distance
        exit_price=None;exit_index=None;reason='TIME'
        for j in range(i+1,min(len(h),i+1+max_hold)):
            low=float(h.low.iloc[j]);high=float(h.high.iloc[j])
            stop=(low<=sl) if side==1 else (high>=sl)
            target=(high>=tp) if side==1 else (low<=tp)
            if stop: # includes both-hit: stop-first conservative
                exit_price=sl*(1-side*slip_bps/10000);reason='SL';exit_index=j;break
            if target:
                exit_price=tp*(1-side*slip_bps/10000);reason='TP';exit_index=j;break
        if exit_price is None:
            exit_index=min(len(h)-1,i+max_hold)
            exit_price=float(h.close.iloc[exit_index])*(1-side*slip_bps/10000)
        gross=(exit_price-entry)*side*qty
        fees=(entry+exit_price)*qty*fee_bps/10000
        net=gross-fees
        # Independent per-strategy return expressed in initial-risk R; not portfolio compounding.
        trades.append({'strategy':strategy,'setup':s['setup'],'direction':s['direction'],'signal_ts':int(s['candle_ts']),
                       'entry_ts':int(h.ts.iloc[i+1]),'exit_ts':int(h.ts.iloc[exit_index]),'entry':entry,'exit':exit_price,
                       'sl':sl,'tp':tp,'quantity':qty,'reason':reason,'gross_usdt':gross,'fees_usdt':fees,
                       'funding_usdt':None,'net_usdt_ex_funding':net,'net_r_ex_funding':net/risk_cash})
        occupied[strategy]=exit_index
    return trades

def metrics(trades):
    if not trades:return {'trades':0,'win_rate':None,'profit_factor':None,'expectancy_r':None,'max_drawdown_r':None,'net_r':0,'fees_usdt':0}
    x=[t['net_r_ex_funding'] for t in trades];wins=[v for v in x if v>0];losses=[v for v in x if v<0]
    gross_win=sum(wins);gross_loss=-sum(losses)
    curve=0;peak=0;dd=0
    for v in x:
        curve+=v;peak=max(peak,curve);dd=max(dd,peak-curve)
    return {'trades':len(x),'win_rate':len(wins)/len(x),'profit_factor':gross_win/gross_loss if gross_loss else None,
            'expectancy_r':sum(x)/len(x),'max_drawdown_r':dd,'net_r':sum(x),
            'fees_usdt':sum(t['fees_usdt'] for t in trades)}

def run(h,m,output,fee_bps,slip_bps,hold,train_fraction):
    if not .5<=train_fraction<1:raise ValueError('train_fraction must be 0.5..1')
    signals=detect(h,m)
    trades=simulate(h,signals,fee_bps,slip_bps,hold)
    split=int(len(h)*train_fraction)
    groups={}
    for strategy in ['S1','S2','S3']:
        t=[x for x in trades if x['strategy']==strategy]
        groups[strategy]={'in_sample':metrics([x for x in t if x['signal_ts']<int(h.ts.iloc[split])]),
                          'out_of_sample':metrics([x for x in t if x['signal_ts']>=int(h.ts.iloc[split])])}
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    with (out/'trades.csv').open('w',newline='') as f:
        if trades:
            w=csv.DictWriter(f,fieldnames=list(trades[0]));w.writeheader();w.writerows(trades)
        else:f.write('strategy,setup,direction,signal_ts,entry_ts,exit_ts,net_r_ex_funding\n')
    result={'assumptions':{'fee_bps_per_side':fee_bps,'slippage_bps_per_side':slip_bps,'max_hold_h1_bars':hold,
                           'train_fraction':train_fraction,'funding':'NOT INCLUDED','entry':'next H1 open',
                           'stop_target_same_bar':'stop first','position_policy':'one per strategy; fixed initial risk',
                           'volume_profile':'approximation from 5m OHLCV; S3 omitted if no m5'},
            'data':{'h1_bars':len(h),'m5_bars':0 if m is None else len(m)},'strategies':groups}
    (out/'backtest_report.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print(json.dumps({'trades':len(trades),'report':str(out/'backtest_report.json')},indent=2))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--h1',required=True);p.add_argument('--m5');p.add_argument('--output',default='output/backtest')
    p.add_argument('--fee-bps',type=float,default=5);p.add_argument('--slippage-bps',type=float,default=2)
    p.add_argument('--max-hold',type=int,default=24);p.add_argument('--train-fraction',type=float,default=.7)
    a=p.parse_args();run(load(a.h1,3600000),load(a.m5,300000) if a.m5 else None,a.output,a.fee_bps,a.slippage_bps,a.max_hold,a.train_fraction)
