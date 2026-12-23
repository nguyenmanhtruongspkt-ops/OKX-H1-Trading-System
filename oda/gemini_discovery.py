"""ODA V0.2.3: list available Gemini models and safely probe one. No billing or trading."""
import argparse,json,os,pathlib,urllib.request,urllib.error
BASE='https://generativelanguage.googleapis.com/v1beta/'

def call(url,key,payload=None):
    headers={'x-goog-api-key':key,'Accept':'application/json'}
    if payload is not None: headers['Content-Type']='application/json'
    req=urllib.request.Request(url,headers=headers,data=None if payload is None else json.dumps(payload).encode(),method='GET' if payload is None else 'POST')
    try:
        with urllib.request.urlopen(req,timeout=40) as r: return json.loads(r.read(500000))
    except urllib.error.HTTPError as e: raise RuntimeError(f'HTTP_{e.code}') from None
    except urllib.error.URLError: raise RuntimeError('NETWORK_ERROR') from None
    except (ValueError,UnicodeError): raise RuntimeError('NON_JSON_RESPONSE') from None

def list_models(key):
    models=[];page=None
    for _ in range(10):
        url=BASE+'models?pageSize=100'+('&pageToken='+urllib.parse.quote(page) if page else '')
        data=call(url,key)
        for m in data.get('models',[]):
            if 'generateContent' in m.get('supportedGenerationMethods',[]):
                models.append({'name':m.get('name'),'display_name':m.get('displayName'),'supports_generate_content':True})
        page=data.get('nextPageToken')
        if not page: break
    return models

def probe(key,model):
    name=model if model.startswith('models/') else 'models/'+model
    payload={'contents':[{'parts':[{'text':'Reply with OK only.'}]}],'generationConfig':{'maxOutputTokens':32}}
    data=call(BASE+name+':generateContent',key,payload)
    parts=data.get('candidates',[{}])[0].get('content',{}).get('parts',[])
    return any(isinstance(p.get('text'),str) and p['text'].strip() for p in parts)

def main():
    p=argparse.ArgumentParser();p.add_argument('--model',default='');p.add_argument('--output',default='output/gemini_discovery.json');a=p.parse_args()
    report={'status':'UNKNOWN','model_candidates':[],'probe':{'status':'NOT_RUN'},'free_tier_verified':False}
    key=os.getenv('GEMINI_API_KEY')
    if not key: report['status']='MISSING_SECRET'
    else:
        try:
            models=list_models(key);report['model_candidates']=models;report['status']='LIST_OK'
            if a.model:
                if a.model not in [m['name'] for m in models] and 'models/'+a.model not in [m['name'] for m in models]:
                    report['probe']={'status':'MODEL_NOT_LISTED'}
                else:
                    try: report['probe']={'status':'SUCCESS' if probe(key,a.model) else 'EMPTY_RESPONSE'}
                    except RuntimeError as e: report['probe']={'status':str(e)}
        except RuntimeError as e: report['status']=str(e)
    out=pathlib.Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'status':report['status'],'models_found':len(report['model_candidates']),'probe':report['probe']}))
    raise SystemExit(0 if report['status']=='LIST_OK' else 1)
if __name__=='__main__':main()
