"""Safe GitHub Models connectivity diagnostic. No source mutations."""
import argparse,json,os,pathlib,urllib.request,urllib.error

ENDPOINT='https://models.github.ai/inference/chat/completions'

def probe(token,model,endpoint=ENDPOINT):
    if not token:
        return {'status':'CONFIG_ERROR','reason':'MISSING_TOKEN'}
    payload={'model':model,'messages':[{'role':'user','content':'Reply with the word OK.'}],'max_tokens':24}
    req=urllib.request.Request(endpoint,data=json.dumps(payload).encode(),headers={
        'Authorization':'Bearer '+token,'Content-Type':'application/json',
        'Accept':'application/json','X-GitHub-Api-Version':'2022-11-28'},method='POST')
    try:
        with urllib.request.urlopen(req,timeout=35) as response:
            code=response.status;ctype=response.headers.get('Content-Type','');raw=response.read(131072)
    except urllib.error.HTTPError as e:
        # Never print response body, which could contain sensitive information.
        return {'status':'HTTP_ERROR','http_status':e.code,'content_type':e.headers.get('Content-Type','')[:80]}
    except urllib.error.URLError as e:
        return {'status':'NETWORK_ERROR','reason':type(e.reason).__name__}
    except TimeoutError:
        return {'status':'TIMEOUT'}
    result={'http_status':code,'content_type':ctype[:80],'bytes_received':len(raw)}
    if not raw:
        return {'status':'EMPTY_RESPONSE',**result}
    try:
        data=json.loads(raw)
    except (ValueError,UnicodeError):
        return {'status':'NON_JSON_RESPONSE',**result}
    if not isinstance(data,dict):
        return {'status':'UNEXPECTED_JSON_SHAPE',**result}
    if 'error' in data:
        return {'status':'API_ERROR_JSON',**result,'error_type':type(data['error']).__name__}
    choices=data.get('choices')
    if not isinstance(choices,list) or not choices or not isinstance(choices[0],dict):
        return {'status':'UNEXPECTED_JSON_SHAPE',**result}
    content=choices[0].get('message',{}).get('content')
    return {'status':'SUCCESS' if isinstance(content,str) and bool(content.strip()) else 'EMPTY_MODEL_MESSAGE',**result,'model_message_present':bool(content)}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--model',default='openai/gpt-4.1-mini');p.add_argument('--output',default='models_diagnostic.json');a=p.parse_args()
    report={'requested_model':a.model,'endpoint_host':'models.github.ai',**probe(os.environ.get('GH_MODELS_TOKEN'),a.model)}
    path=pathlib.Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    raise SystemExit(0 if report['status']=='SUCCESS' else 1)
