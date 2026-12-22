"""V1.3.3 offline diagnostics. Does not alter trading rules or submit orders."""
import argparse, csv, json, math
from pathlib import Path
import pandas as pd
from strategies import indicators, pivots


def s2_stages(h):
    """Counts independent historical stage occurrences, not a trade funnel.
    Pivot must have 3 subsequent closed candles before a sweep can use it.
    This is an explanatory proxy matching the V1.3.2 S2 thresholds.
    """
    x=indicators(h); hi,lo=pivots(x)
    totals={k:0 for k in ['confirmed_pivots','sweeps','choch_displacements','ob_candidates','retests','confirmed_signals']}
    totals['confirmed_pivots']=len(hi)+len(lo)
    for side,sgn,points in [('LONG',1,lo),('SHORT',-1,hi)]:
        for j in range(20,len(x)-2):
            prior=[i for i in points if i+3<j]
            if not prior:continue
            level=x.low.iloc[prior[-1]] if sgn==1 else x.high.iloc[prior[-1]]
            sw=x.iloc[j]
            swept=(sw.low<level and sw.close>level) if sgn==1 else (sw.high>level and sw.close<level)
            if not swept:continue
            totals['sweeps']+=1
            opposite=x.high.iloc[j-5:j].max() if sgn==1 else x.low.iloc[j-5:j].min()
            breaks=[i for i in range(j+1,min(j+7,len(x))) if (x.close.iloc[i]-opposite)*sgn>0 and abs(x.close.iloc[i]-x.open.iloc[i])>=1.2*x.atr.iloc[i]]
            if not breaks:continue
            totals['choch_displacements']+=1
            b=breaks[0]
            candidates=[i for i in range(j,b) if (x.close.iloc[i]-x.open.iloc[i])*sgn<0]
            if not candidates:continue
            totals['ob_candidates']+=1
            ob=x.iloc[candidates[-1]]
            for k in range(b+1,min(b+7,len(x))):
                c=x.iloc[k]
                if c.low<=ob.high and c.high>=ob.low:
                    totals['retests']+=1
                    extreme=sw.low if sgn==1 else sw.high
                    if (c.close-c.open)*sgn>0 and (c.close-extreme)*sgn>0:
                        totals['confirmed_signals']+=1
                    break
    return totals


def summarize_trades(path):
    if not Path(path).exists():return []
    d=pd.read_csv(path)
    if d.empty:return []
    out=[]
    for (strategy,setup),g in d.groupby(['strategy','setup']):
        r=g['net_r_ex_funding'].astype(float)
        wins=r[r>0].sum();loss=-r[r<0].sum()
        out.append({'strategy':strategy,'setup':setup,'trades':len(g),'win_rate':float((r>0).mean()),
            'expectancy_r_ex_funding':float(r.mean()),'net_r_ex_funding':float(r.sum()),
            'profit_factor_ex_funding':float(wins/loss) if loss>0 else None,
            'fees_usdt':float(g['fees_usdt'].sum()),'funding':'NOT INCLUDED'})
    return out


def audit_contracts(metadata,symbol,trades_path):
    """Feasibility estimate for linear USDT swaps only. No live sizing or rounding applied."""
    info=metadata.get(symbol)
    if not info:return {'status':'MISSING_INSTRUMENT_METADATA'}
    fields={k:info.get(k) for k in ['instId','ctType','ctVal','ctValCcy','lotSz','minSz','tickSz','settleCcy']}
    try:
        ct=float(info['ctVal']);lot=float(info['lotSz']);minimum=float(info['minSz'])
        if ct<=0 or lot<=0 or minimum<=0 or info.get('ctType')!='linear':raise ValueError()
    except (ValueError,TypeError,KeyError):return {'status':'UNSUPPORTED_OR_INCOMPLETE_METADATA','fields':fields}
    d=pd.read_csv(trades_path) if Path(trades_path).exists() else pd.DataFrame()
    if d.empty:return {'status':'NO_TRADES','fields':fields}
    invalid=0
    for _,row in d.iterrows():
        base_qty=float(row['quantity_base_proxy'])
        raw_contracts=base_qty/ct
        if raw_contracts<minimum:invalid+=1
    return {'status':'APPROXIMATE_ONLY','fields':fields,'trades_below_minimum_contracts':invalid,
            'trades_checked':len(d),'note':'No lot rounding, margin, liquidation or realized contract PnL applied'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--data',default='data');p.add_argument('--results',default='output/backtest');p.add_argument('--out',default='output/diagnostics')
    a=p.parse_args();root=Path(a.data);out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    metadata_path=root/'instrument_metadata.json'
    metadata=json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
    reports={}
    for file in sorted(root.glob('*_H1.csv')):
        symbol=file.name[:-7]
        h=pd.read_csv(file)
        trades=a.results+'/'+symbol+'/trades.csv'
        reports[symbol]={'s2_stages':s2_stages(h),'setup_performance':summarize_trades(trades),
                         'contract_feasibility':audit_contracts(metadata,symbol,trades),
                         'funding_status':'NOT INCLUDED IN PNL; no claim of after-funding performance'}
    (out/'diagnostics.json').write_text(json.dumps(reports,indent=2,allow_nan=False))
    print(json.dumps({k:{'s2_sweeps':v['s2_stages']['sweeps'],'setups':len(v['setup_performance'])} for k,v in reports.items()},indent=2))

if __name__=='__main__':main()
