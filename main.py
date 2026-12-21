import json,time,os
from pathlib import Path
import pandas as pd
from okx import instruments,candles
from strategies import s1,s2,s3,indicators
from notifications import dispatch

def main():
    cfg=json.loads(Path('config.json').read_text());out=Path('output');out.mkdir(exist_ok=True)
    signals=[];errors=[];report=[]
    try:live=instruments()
    except Exception as e:
        live=set();errors.append('Instrument discovery failed: '+str(e))
    for sym in cfg['symbols']:
        row={'symbol':sym,'strategies':{},'status':'UNKNOWN'}
        if sym not in live:
            row['status']='UNAVAILABLE';row['reason']='Not a live USDT-settled swap or instrument lookup failed'
            report.append(row);continue
        try:
            h=candles(sym,'1H',260)
            if len(h)<220:raise ValueError('insufficient H1 history')
            latest=h.iloc[-1];row['status']='SCANNED';row['h1_bars']=len(h)
            row['last_candle_open_utc']=pd.to_datetime(int(latest.ts),unit='ms',utc=True).isoformat()
            row['last_candle_close_utc']=pd.to_datetime(int(latest.ts)+3600000,unit='ms',utc=True).isoformat()
            ind=indicators(h).iloc[-1]
            row['indicators']={k:round(float(ind[k]),8) for k in ['close','ema50','ema200','atr','volavg','volume']}
            # 5m history must cover entire previous UTC day, even at end of current day.
            current_day=pd.to_datetime(int(latest.ts),unit='ms',utc=True).floor('D')
            bars_since_day=int((int(latest.ts)-int(current_day.timestamp()*1000))/300000)
            m=candles(sym,'5m',max(650,bars_since_day+288+20))
            row['m5_bars']=len(m)
            results=[]
            a,n=s1(h);results.append(('S1',a,n,None))
            a,n=s2(h);results.append(('S2',a,n,None))
            a,n,profile=s3(h,m);results.append(('S3',a,n,profile))
            for name,found,notes,prof in results:
                row['strategies'][name]={'status':'SIGNAL' if found else 'NO_SETUP','signals':len(found),'reasons':notes,'profile':prof}
                for z in found:
                    z['symbol']=sym;z['timeframe']='1H'
                    z['id']=f"{sym}:{z['strategy']}:{z['setup']}:{z['direction']}:{z['candle_ts']}"
                    age=(time.time()*1000-(z['candle_ts']+3600000))/60000
                    if 0<=age<=cfg['max_signal_age_minutes']:signals.append(z)
                    else:row['strategies'][name]['reasons'].append('signal stale, not exported')
        except Exception as e:
            row['status']='ERROR';row['reason']=str(e);errors.append(sym+': '+str(e))
        report.append(row)
    for name,obj in [('signals.json',signals),('errors.json',errors),('scan_report.json',report)]:
        (out/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False))
    lines=['symbol,strategy,status,signals,reason']
    import csv
    with (out/'scan_summary.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['symbol','strategy','status','signals','reason'])
        for row in report:
            for name in ['S1','S2','S3']:
                s=row['strategies'].get(name,{})
                w.writerow([row['symbol'],name,s.get('status',row['status']),s.get('signals',0),'; '.join(s.get('reasons',[row.get('reason','')]))])
    print(json.dumps({'scanned':sum(x['status']=='SCANNED' for x in report),'signals':len(signals),'errors':errors},indent=2))
    if os.getenv('SEND_TELEGRAM','false').lower()=='true':
        dispatch(signals,out)
if __name__=='__main__':main()
