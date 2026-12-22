"""V1.3.4 read-only audit of V1.3.3 artifacts. Does not certify strategy code."""
import argparse,csv,json,math,pathlib

def audit(root):
    root=pathlib.Path(root); findings=[]; summary={}
    def flag(level,code,detail): findings.append(dict(severity=level,code=code,detail=detail))
    reports=list(root.rglob('backtest_report*.json'))
    trades=list(root.rglob('trades*.csv'))
    if not reports: flag('BLOCKER','MISSING_REPORT','No backtest_report JSON found')
    if not trades: flag('BLOCKER','MISSING_TRADES','No trades CSV found')
    for p in reports:
        try:
            r=json.loads(p.read_text(encoding='utf-8')); d=r.get('data',{}); a=r.get('assumptions',{})
            if d.get('eligible_h1_closes',0)<1: flag('BLOCKER','EMPTY_WINDOW',str(p))
            if a.get('funding')=='NOT INCLUDED': flag('LIMITATION','FUNDING_MISSING',str(p))
            if a.get('contract_lot_tick_rounding')=='NOT INCLUDED': flag('LIMITATION','CONTRACT_ROUNDING_MISSING',str(p))
            if a.get('liquidation')=='NOT INCLUDED': flag('LIMITATION','LIQUIDATION_MISSING',str(p))
            if a.get('same_bar_stop_target')!='stop first': flag('REVIEW','INTRABAR_POLICY',str(p))
            if a.get('entry')!='next bar open': flag('REVIEW','ENTRY_POLICY',str(p))
            summary[p.name]={'eligible_h1_closes':d.get('eligible_h1_closes'),'split_ts':d.get('split_ts')}
        except (ValueError,OSError,TypeError) as e: flag('BLOCKER','BAD_REPORT',f'{p}: {type(e).__name__}')
    for p in trades:
        try:
            with p.open(newline='',encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
            previous={}; checked=0
            for i,t in enumerate(rows,2):
                try:
                    sig=int(t['signal_ts']); ent=int(t['entry_ts']); ex=int(t['exit_ts']); entry=float(t['entry']); sl=float(t['sl']); tp=float(t['tp']); qty=float(t['quantity_base_proxy']); net=float(t['net_r_ex_funding'])
                    if not all(map(math.isfinite,[entry,sl,tp,qty,net])) or min(entry,sl,tp,qty)<=0: flag('BLOCKER','BAD_NUMERIC',f'{p.name}:{i}')
                    if not(sig<ent<=ex): flag('BLOCKER','TIME_ORDER',f'{p.name}:{i}')
                    direction=t['direction']
                    if direction=='LONG' and not(sl<entry<tp): flag('BLOCKER','LONG_BRACKET',f'{p.name}:{i}')
                    if direction=='SHORT' and not(tp<entry<sl): flag('BLOCKER','SHORT_BRACKET',f'{p.name}:{i}')
                    if direction not in ('LONG','SHORT'): flag('BLOCKER','DIRECTION',f'{p.name}:{i}')
                    key=t['strategy']; prior=previous.get(key)
                    if prior is not None and ent<prior: flag('REVIEW','POSITION_OVERLAP',f'{p.name}:{i} strategy={key}')
                    previous[key]=max(ex,previous.get(key,ex)); checked+=1
                except (KeyError,ValueError,TypeError): flag('BLOCKER','BAD_TRADE_ROW',f'{p.name}:{i}')
            summary[p.name]={'trades_checked':checked}
        except (OSError,UnicodeError) as e: flag('BLOCKER','BAD_CSV',f'{p}: {type(e).__name__}')
    flag('REQUIRES_CODE_REVIEW','LOOKAHEAD_NOT_PROVEN','Artifact checks cannot prove strategies use only closed historical bars or that M5 volume profiles exclude future data')
    flag('REQUIRES_CODE_REVIEW','SPLIT_NOT_PROVEN','Need source-level check of train/test split and indicator warm-up')
    flag('REQUIRES_CODE_REVIEW','EXECUTION_NOT_PROVEN','Need candle-by-candle fixture tests for gap, SL_BOTH and fees')
    return {'version':'1.3.4','status':'AUDIT_NOT_CERTIFIED','summary':summary,'findings':findings}

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--input',default='output/backtest');ap.add_argument('--output',default='output/audit_v134.json');args=ap.parse_args()
    result=audit(args.input);out=pathlib.Path(args.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({'status':result['status'],'findings':len(result['findings']),'report':str(out)}))
    raise SystemExit(1 if any(f['severity']=='BLOCKER' for f in result['findings']) else 0)
