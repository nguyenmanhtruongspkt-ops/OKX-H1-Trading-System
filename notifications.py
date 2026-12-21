"""Telegram delivery, fail-closed GitHub Issues reservation, sanitized diagnostics."""
import os,json,hashlib
from pathlib import Path
import requests

API='https://api.github.com'

def text(s):
    names={'S1':'PRICE ACTION + VOLUME','S2':'SMART MONEY CONCEPTS','S3':'AUCTION MARKET THEORY'}
    return (f"[{s['strategy']}] {names[s['strategy']]} | PAPER SIGNAL\n"
            f"{s['symbol']} H1 | {s['direction']} | {s['setup']}\n"
            f"Entry reference: {s['entry']}\nSL: {s['stop_loss']}\n"
            f"TP: {s['take_profit']} | R:R {s['rr']}\n"
            f"Candle open (UTC ms): {s['candle_ts']}\n"
            f"ID: {s['id']}\nResearch alert only. No order placed.")

def safe_error(exc):
    # Never log URL, response body, request headers or raw exception: token is in URL.
    if isinstance(exc,requests.HTTPError):
        response=exc.response
        status=response.status_code if response is not None else 'unknown'
        reason={400:'Bad request or invalid chat ID',401:'Invalid bot token',403:'Bot blocked or insufficient chat permissions',404:'Bot endpoint not found; check token',429:'Telegram rate limited'}.get(status,'Telegram HTTP error')
        return {'category':'HTTP','http_status':status,'hint':reason}
    if isinstance(exc,requests.Timeout):return {'category':'TIMEOUT','hint':'Delivery uncertain; do not retry automatically'}
    if isinstance(exc,requests.RequestException):return {'category':'NETWORK','hint':'Network request failed; delivery uncertain'}
    return {'category':type(exc).__name__,'hint':'Inspect configuration and permissions without exposing secrets'}

def telegram(message,bot,chat):
    response=requests.post(f'https://api.telegram.org/bot{bot}/sendMessage',json={'chat_id':chat,'text':message},timeout=20)
    response.raise_for_status()
    data=response.json()
    if not data.get('ok'):raise ValueError('Telegram returned ok=false')
    return data.get('result',{}).get('message_id')

def connection_test(out='output'):
    Path(out).mkdir(exist_ok=True)
    bot=os.getenv('TELEGRAM_BOT_TOKEN');chat=os.getenv('TELEGRAM_CHAT_ID')
    result={'mode':'TEST_TELEGRAM','status':'FAILED'}
    if not bot or not chat:
        result['diagnostic']={'category':'CONFIG','hint':'Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID repository secrets'}
    else:
        try:
            mid=telegram('OKX H1 SYSTEM TEST\nTelegram connection test only. No trading signal or order.',bot,chat)
            result={'mode':'TEST_TELEGRAM','status':'SUCCESS','telegram_message_id':mid}
        except Exception as e:result['diagnostic']=safe_error(e)
    (Path(out)/'telegram_test_report.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    if result['status']!='SUCCESS':raise RuntimeError('Telegram test failed; inspect sanitized telegram_test_report.json')

def github(method,path,token,**kwargs):
    res=requests.request(method,API+path,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'},timeout=20,**kwargs)
    res.raise_for_status()
    return res.json() if res.content else {}

def dispatch(signals,out):
    keys=['TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID','GITHUB_TOKEN','GITHUB_REPOSITORY']
    missing=[x for x in keys if not os.getenv(x)]
    if missing:raise RuntimeError('Missing environment names: '+','.join(missing))
    bot=os.environ['TELEGRAM_BOT_TOKEN'];chat=os.environ['TELEGRAM_CHAT_ID']
    token=os.environ['GITHUB_TOKEN'];repo=os.environ['GITHUB_REPOSITORY']
    results=[]
    for s in signals:
        title='OKX-H1-'+hashlib.sha256(s['id'].encode()).hexdigest()[:24]
        try:
            page=1;existing=False
            while True:
                batch=github('GET',f'/repos/{repo}/issues',token,params={'state':'all','per_page':100,'page':page})
                if any(x.get('title')==title for x in batch if 'pull_request' not in x):existing=True;break
                if len(batch)<100:break
                page+=1
                if page>20:raise RuntimeError('Ledger too large; fail closed')
            if existing:
                results.append({'id':s['id'],'status':'SKIPPED_RESERVED','hint':'Inspect existing GitHub Issue; no resend'});continue
            issue=github('POST',f'/repos/{repo}/issues',token,json={'title':title,'body':json.dumps({'signal_id':s['id'],'status':'RESERVED','signal':s},indent=2)})
            num=issue['number']
            try:mid=telegram(text(s),bot,chat)
            except Exception as e:
                results.append({'id':s['id'],'status':'UNKNOWN_DELIVERY','issue':num,'diagnostic':safe_error(e)})
                continue
            try:
                github('PATCH',f'/repos/{repo}/issues/{num}',token,json={'state':'closed','body':json.dumps({'signal_id':s['id'],'status':'SENT','telegram_message_id':mid,'signal':s},indent=2)})
                status='SENT'
            except Exception:status='SENT_LEDGER_UPDATE_FAILED'
            results.append({'id':s['id'],'status':status,'issue':num})
        except Exception as e:
            results.append({'id':s['id'],'status':'ERROR','diagnostic':safe_error(e)})
            break
    Path(out).mkdir(exist_ok=True)
    (Path(out)/'delivery_report.json').write_text(json.dumps(results,indent=2))
    if any(x['status'] in ('ERROR','UNKNOWN_DELIVERY','SENT_LEDGER_UPDATE_FAILED') for x in results):
        raise RuntimeError('Delivery requires review; inspect delivery_report.json and GitHub Issues')
