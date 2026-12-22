"""Research-only OKX linear-swap feasibility overlay; never places orders."""
import argparse,csv,json,math,pathlib
from decimal import Decimal,ROUND_FLOOR

def D(x): return Decimal(str(x))
def floor_step(x,step):
    if D(step)<=0: raise ValueError('step must be positive')
    return (D(x)/D(step)).to_integral_value(rounding=ROUND_FLOOR)*D(step)
def load_funding(path):
    if not path: return None
    events=[]
    with open(path,newline='',encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            events.append((int(row['ts']),D(row['rate'])))
    return sorted(events)
def process(trades,meta,capital=350,risk=.005,leverage=3,funding=None):
    if capital<=0 or not 0<risk<=1 or not 0<leverage<=100: raise ValueError('invalid simulation settings')
    ct=D(meta['ctVal']); lot=D(meta['lotSz']); minimum=D(meta['minSz']); tick=D(meta['tickSz'])
    if any(v<=0 for v in (ct,lot,minimum,tick)): raise ValueError('invalid contract metadata')
    result=[]
    for t in trades:
        row=dict(t); direction=t['direction']; entry=D(t['entry']); stop=D(t['sl']); exitp=D(t['exit']); start=int(t['entry_ts']); end=int(t['exit_ts'])
        if direction not in ('LONG','SHORT') or min(entry,stop,exitp)<=0 or start>end: raise ValueError('invalid trade')
        distance=abs(entry-stop)
        if distance<=0: raise ValueError('zero stop distance')
        base_qty=D(capital)*D(risk)/distance
        contracts=floor_step(base_qty/ct,lot)
        qty=contracts*ct
        notional=qty*entry
        margin=notional/D(leverage)
        reasons=[]
        if contracts<minimum: reasons.append('BELOW_MIN_ORDER')
        if margin>D(capital): reasons.append('INSUFFICIENT_INITIAL_MARGIN')
        if entry%tick or stop%tick: reasons.append('PRICE_NOT_TICK_ALIGNED')
        if funding is None: reasons.append('FUNDING_UNAVAILABLE')
        # Funding cash flows: long pays when rate positive; short receives.
        funding_cash=None
        if funding is not None:
            sign=D(1) if direction=='LONG' else D(-1)
            funding_cash=sum((-sign*qty*entry*rate for ts,rate in funding if start<ts<=end),D(0))
        gross=(exitp-entry)*qty*(D(1) if direction=='LONG' else D(-1))
        # Reuse existing reported per-base fee ratio to avoid double charging.
        oldqty=D(t['quantity_base_proxy']); fees=D(t['fees_usdt'])*qty/oldqty if oldqty>0 else D(0)
        net_ex=gross-fees
        row.update(contracts=str(contracts),quantity_base=str(qty),initial_margin_usdt=str(margin),notional_usdt=str(notional),gross_usdt_recomputed=str(gross),fees_usdt_scaled=str(fees),net_usdt_ex_funding=str(net_ex),funding_usdt=None if funding_cash is None else str(funding_cash),net_usdt_incl_funding=None if funding_cash is None else str(net_ex+funding_cash),feasible=not any(x in reasons for x in ('BELOW_MIN_ORDER','INSUFFICIENT_INITIAL_MARGIN')),flags='|'.join(reasons))
        result.append(row)
    return result

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--trades',required=True);ap.add_argument('--diagnostics',required=True);ap.add_argument('--symbol',required=True);ap.add_argument('--funding');ap.add_argument('--output',required=True);ap.add_argument('--capital',type=float,default=350);ap.add_argument('--risk',type=float,default=.005);ap.add_argument('--leverage',type=float,default=3);args=ap.parse_args()
    with open(args.diagnostics,encoding='utf-8') as f: diagnostic=json.load(f)
    meta=diagnostic[args.symbol]['contract_feasibility']['fields']
    with open(args.trades,newline='',encoding='utf-8-sig') as f: trades=list(csv.DictReader(f))
    rows=process(trades,meta,args.capital,args.risk,args.leverage,load_funding(args.funding))
    out=pathlib.Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
    if rows:
        with out.open('w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    else: out.write_text('NO_TRADES\n',encoding='utf-8')
    report={'status':'RESEARCH_ONLY_NOT_VALIDATED','symbol':args.symbol,'trades':len(rows),'feasible_count':sum(r['feasible'] for r in rows),'funding':'HISTORICAL_INPUT' if args.funding else 'NOT_INCLUDED','liquidation':'NOT_MODELED','margin':'SINGLE_TRADE_ONLY_NO_PORTFOLIO_NETTING','notes':['Funding uses entry price as mark-price proxy; not exchange-exact','Tick-size mismatch is flagged, not corrected','Fees scaled from baseline; fill/slippage not recalculated','No margin maintenance, liquidation, or equity evolution modeled']}
    out.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
if __name__=='__main__': main()
