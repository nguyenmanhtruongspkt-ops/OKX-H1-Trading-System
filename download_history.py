"""Download genuine, confirmed OKX OHLCV to CSV for offline V1.3 backtesting."""
import argparse,json,time
from pathlib import Path
import requests
import pandas as pd
BASE='https://www.okx.com'
STEP={'1H':3600000,'5m':300000}
COLUMNS=['ts','open','high','low','close','volume']

class DataError(RuntimeError):pass

def request_data(session,path,params):
    for attempt in range(5):
        try:
            resp=session.get(BASE+path,params=params,timeout=25)
            if resp.status_code in (429,500,502,503,504):
                if attempt==4:resp.raise_for_status()
                time.sleep(min(2**attempt,12));continue
            resp.raise_for_status()
            payload=resp.json()
            if payload.get('code')!='0':raise DataError('OKX API code: '+str(payload.get('code')))
            return payload['data']
        except (requests.Timeout,requests.ConnectionError):
            if attempt==4:raise
            time.sleep(min(2**attempt,12))
    raise DataError('Retries exhausted')

def live_swaps(session):
    data=request_data(session,'/api/v5/public/instruments',{'instType':'SWAP'})
    return {x['instId'] for x in data if x.get('state')=='live' and x.get('settleCcy')=='USDT'}

def fetch(session,symbol,bar,days,max_pages=700,delay=.15,now_ms=None):
    if bar not in STEP or not (1<=days<=365):raise ValueError('Unsupported bar or days')
    now_ms=int(time.time()*1000) if now_ms is None else int(now_ms)
    step=STEP[bar]
    # End on latest fully closed candle. Data before cutoff is not required.
    end_open=(now_ms//step-1)*step
    cutoff=end_open-days*86400000+step
    rows={};cursor=None;oldest=None
    for page in range(max_pages):
        params={'instId':symbol,'bar':bar,'limit':'100'}
        if cursor is not None:params['after']=str(cursor)
        raw=request_data(session,'/api/v5/market/history-candles',params)
        if not raw:break
        ts_values=[int(x[0]) for x in raw]
        minimum=min(ts_values)
        if oldest is not None and minimum>=oldest:raise DataError('Pagination did not advance')
        oldest=minimum
        for x in raw:
            if len(x)<9:raise DataError('Malformed candle')
            t=int(x[0])
            if x[8]=='1' and cutoff<=t<=end_open:
                rows[t]=[t,*[float(x[i]) for i in (1,2,3,4,5)]]
        if minimum<=cutoff:break
        cursor=minimum
        if delay:time.sleep(delay)
    else:raise DataError('Page budget exceeded; reduce history days or increase max-pages')
    if not rows:raise DataError('No confirmed candles')
    d=pd.DataFrame(list(rows.values()),columns=COLUMNS).sort_values('ts').reset_index(drop=True)
    if len(d)<2 or not (d.ts.diff().dropna()==step).all():raise DataError('Missing intervals in returned history')
    if d.ts.iloc[-1]!=end_open:raise DataError('Latest closed candle missing')
    if d.ts.iloc[0]>cutoff:raise DataError('Requested history incomplete at start')
    if (d.volume<0).any() or (d.low<=0).any() or (d.low>d.high).any():raise DataError('Invalid OHLCV')
    return d

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--symbols',default='BTC-USDT-SWAP,ETH-USDT-SWAP,SOL-USDT-SWAP,BNB-USDT-SWAP,OKB-USDT-SWAP')
    p.add_argument('--h1-days',type=int,default=90)
    p.add_argument('--m5-days',type=int,default=14)
    p.add_argument('--max-pages',type=int,default=700)
    p.add_argument('--output',default='data')
    args=p.parse_args();out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    session=requests.Session();available=live_swaps(session);report=[];success=0
    for sym in [s.strip() for s in args.symbols.split(',') if s.strip()]:
        if sym not in available:
            report.append({'symbol':sym,'status':'UNAVAILABLE','note':'Not a live USDT-settled swap'});continue
        row={'symbol':sym,'status':'OK','bars':{}}
        for bar,days,suffix in [('1H',args.h1_days,'H1'),('5m',args.m5_days,'5m')]:
            try:
                df=fetch(session,sym,bar,days,args.max_pages)
                df.to_csv(out/f'{sym}_{suffix}.csv',index=False)
                row['bars'][suffix]=len(df)
            except Exception as e:
                row['status']='PARTIAL' if row['bars'] else 'FAILED'
                row.setdefault('errors',[]).append(f'{bar}: {type(e).__name__}: {str(e)[:160]}')
        if 'H1' in row['bars']:success+=1
        report.append(row)
    (out/'download_report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if success==0:raise SystemExit('No usable H1 data downloaded')
if __name__=='__main__':main()
