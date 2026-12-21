"""Fail-closed Telegram delivery with GitHub Issues as persistent reservation ledger.

One issue per signal ID is created BEFORE sending. If a process crashes after
reservation, automatic retries are suppressed (at-most-once attempt, not guaranteed
delivery). Manually inspect issue state to reconcile uncertain deliveries.
"""
import os,json,hashlib,time
from pathlib import Path
import requests

API='https://api.github.com'
LABEL='okx-h1-signal'

def text(signal):
    titles={'S1':'PRICE ACTION + VOLUME','S2':'SMART MONEY CONCEPTS','S3':'AUCTION MARKET THEORY'}
    return (f"[{signal['strategy']}] {titles[signal['strategy']]} | PAPER SIGNAL\n"
            f"{signal['symbol']} H1 | {signal['direction']} | {signal['setup']}\n"
            f"Entry reference: {signal['entry']}\nSL: {signal['stop_loss']}\n"
            f"TP: {signal['take_profit']} | R:R {signal['rr']}\n"
            f"Candle open (UTC ms): {signal['candle_ts']}\n"
            f"ID: {signal['id']}\nResearch alert only. No order placed.")

def github(method,path,token,**kwargs):
    r=requests.request(method,API+path,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'},timeout=20,**kwargs)
    r.raise_for_status()
    return r.json() if r.content else {}

def telegram(msg,token,chat):
    r=requests.post(f'https://api.telegram.org/bot{token}/sendMessage',json={'chat_id':chat,'text':msg},timeout=20)
    r.raise_for_status()
    data=r.json()
    if not data.get('ok'):raise RuntimeError('Telegram rejected message')
    return data.get('result',{}).get('message_id')

def dispatch(signals,out):
    keys=['TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID','GITHUB_TOKEN','GITHUB_REPOSITORY']
    missing=[k for k in keys if not os.getenv(k)]
    if missing:raise RuntimeError('Missing required environment: '+','.join(missing))
    token=os.environ['GITHUB_TOKEN']; repo=os.environ['GITHUB_REPOSITORY']
    bot=os.environ['TELEGRAM_BOT_TOKEN'];chat=os.environ['TELEGRAM_CHAT_ID']
    results=[]
    for s in signals:
        digest=hashlib.sha256(s['id'].encode()).hexdigest()[:24]
        title='OKX-H1-'+digest
        try:
            # Query open AND closed issues: reservation survives workflow runs.
            # Search by title is only a pre-check; concurrency in workflow prevents race.
            existing=[]
            page=1
            while True:
                batch=github('GET',f'/repos/{repo}/issues',token,params={'state':'all','per_page':100,'page':page})
                existing.extend(i for i in batch if 'pull_request' not in i)
                if len(batch)<100:break
                page+=1
                if page>20:raise RuntimeError('Issue ledger pagination limit; fail closed')
            if any(i.get('title')==title for i in existing):
                results.append({'id':s['id'],'status':'SKIPPED_RESERVED'});continue
            issue=github('POST',f'/repos/{repo}/issues',token,json={'title':title,'body':json.dumps({'signal_id':s['id'],'status':'RESERVED','signal':s},indent=2)})
            number=issue['number']
            # No retries on ambiguous Telegram failures to avoid duplicate alerts.
            try:
                msg_id=telegram(text(s),bot,chat)
            except Exception as e:
                results.append({'id':s['id'],'status':'UNKNOWN_DELIVERY','issue':number,'error':type(e).__name__})
                # Leave reserved, requires manual reconciliation.
                continue
            try:
                github('PATCH',f'/repos/{repo}/issues/{number}',token,json={'state':'closed','body':json.dumps({'signal_id':s['id'],'status':'SENT','telegram_message_id':msg_id,'signal':s},indent=2)})
                status='SENT'
            except Exception:
                status='SENT_LEDGER_UPDATE_FAILED'
            results.append({'id':s['id'],'status':status,'issue':number})
        except Exception as e:
            results.append({'id':s['id'],'status':'ERROR','error':type(e).__name__})
            # Stop on ledger failure, never send without reservation.
            break
    (Path(out)/'delivery_report.json').write_text(json.dumps(results,indent=2))
    if any(x['status'] in ('ERROR','UNKNOWN_DELIVERY','SENT_LEDGER_UPDATE_FAILED') for x in results):
        raise RuntimeError('Telegram delivery requires review; inspect delivery_report.json and GitHub Issues')
