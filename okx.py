import requests
import pandas as pd
BASE="https://www.okx.com"
def get(path, params):
    r=requests.get(BASE+path,params=params,timeout=20); r.raise_for_status()
    obj=r.json()
    if obj.get("code")!="0": raise RuntimeError(str(obj))
    return obj["data"]
def instruments():
    return {x["instId"] for x in get("/api/v5/public/instruments",{"instType":"SWAP"}) if x.get("state")=="live" and x.get("settleCcy")=="USDT"}
def candles(symbol,bar="1H",limit=300):
    data=get("/api/v5/market/history-candles",{"instId":symbol,"bar":bar,"limit":str(limit)})
    rows=[]
    for x in data:
        if len(x)<9 or x[8]!="1": continue
        rows.append(dict(ts=int(x[0]),open=float(x[1]),high=float(x[2]),low=float(x[3]),close=float(x[4]),volume=float(x[5])))
    df=pd.DataFrame(rows).sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
    if len(df)>1 and not (df.ts.diff().dropna()==(3600000 if bar=="1H" else 300000)).all():
        raise ValueError("Missing or irregular candles")
    return df
