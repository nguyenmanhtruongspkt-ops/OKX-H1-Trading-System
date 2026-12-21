import json,os,time
from pathlib import Path
import requests
from okx import instruments,candles
from strategies import s1,s2,s3

def send(msg):
    token=os.getenv("TELEGRAM_BOT_TOKEN");chat=os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:raise RuntimeError("Telegram secrets missing")
    r=requests.post(f"https://api.telegram.org/bot{token}/sendMessage",json={"chat_id":chat,"text":msg},timeout=20)
    r.raise_for_status()
    if not r.json().get("ok"):raise RuntimeError("Telegram API error")

def main():
    cfg=json.loads(Path("config.json").read_text()); out=Path("output");out.mkdir(exist_ok=True)
    live=instruments();signals=[];errors=[]
    for sym in cfg["symbols"]:
        if sym not in live:
            errors.append(f"{sym}: unavailable USDT-settled live swap");continue
        try:
            h=candles(sym)
            if len(h)<220:raise ValueError("insufficient H1 history")
            m=candles(sym,"5m",300)
            found=s1(h)+s2(h)+s3(h,m)
            for x in found:
                x["symbol"]=sym;x["timeframe"]="1H"
                x["id"]=f'{sym}:{x["strategy"]}:{x["setup"]}:{x["direction"]}:{x["candle_ts"]}'
                age=(time.time()*1000-(x["candle_ts"]+3600000))/60000
                if 0<=age<=cfg["max_signal_age_minutes"]:signals.append(x)
        except Exception as e:errors.append(f"{sym}: {e}")
    # Artifacts are not a persistent dedup store across workflow runs.
    (out/"signals.json").write_text(json.dumps(signals,indent=2))
    (out/"errors.json").write_text(json.dumps(errors,indent=2))
    print(json.dumps({"signals":len(signals),"errors":errors},indent=2))
    if os.getenv("SEND_TELEGRAM","false").lower()=="true":
        # Fail closed: no cross-run persistent deduplication in V1.
        raise RuntimeError("Telegram disabled until persistent deduplication is implemented")
if __name__=="__main__":main()
