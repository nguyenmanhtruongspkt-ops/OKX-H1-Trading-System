import requests,time
import pandas as pd
BASE="https://www.okx.com"
def get(path,params):
    for attempt in range(3):
        try:
            response=requests.get(BASE+path,params=params,timeout=20);response.raise_for_status()
            obj=response.json()
            if obj.get("code")!="0":raise RuntimeError(str(obj))
            return obj["data"]
        except (requests.RequestException,ValueError):
            if attempt==2:raise
            time.sleep(1+attempt)
def instruments():
    return {x['instId'] for x in get('/api/v5/public/instruments',{'instType':'SWAP'}) if x.get('state')=='live' and x.get('settleCcy')=='USDT'}
def candles(symbol,bar='1H',needed=250):
    step={'1H':3600000,'5m':300000}[bar]
    rows=[]; cursor=None
    for _ in range((needed+99)//100+2):
        params={'instId':symbol,'bar':bar,'limit':'100'}
        if cursor is not None:params['after']=str(cursor)
        data=get('/api/v5/market/history-candles',params)
        if not data:break
        for x in data:
            if len(x)>=9 and x[8]=='1':
                rows.append({'ts':int(x[0]),'open':float(x[1]),'high':float(x[2]),'low':float(x[3]),'close':float(x[4]),'volume':float(x[5])})
        oldest=min(int(x[0]) for x in data)
        if cursor is not None and oldest>=cursor:raise ValueError('Pagination not advancing')
        cursor=oldest
        if len(rows)>=needed:break
        time.sleep(.12)
    if not rows:raise ValueError('No confirmed candles')
    d=pd.DataFrame(rows).drop_duplicates('ts').sort_values('ts').reset_index(drop=True)
    if len(d)>1 and not (d.ts.diff().dropna()==step).all():raise ValueError('Missing candles or inconsistent timestamp intervals')
    if (d.high<d.low).any() or (d.volume<0).any():raise ValueError('Invalid OHLCV')
    return d
