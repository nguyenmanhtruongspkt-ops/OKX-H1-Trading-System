"""ODA 0.2.2: bounded Gemini proposal, no live trading, no auto-merge."""
import argparse,json,os,pathlib,re,urllib.request,urllib.error

ROOT=pathlib.Path(__file__).resolve().parents[1]
ALLOWED={'oda/candidates/tick_size_v135b.py','tests/test_tick_size_v135b.py'}
MODEL_PATTERN=re.compile(r'^[a-zA-Z0-9._-]+$')

def validate(data):
    if not isinstance(data,dict) or not isinstance(data.get('files'),list): raise ValueError('Missing files list')
    files=data['files']
    if len(files)!=2 or {f.get('path') for f in files if isinstance(f,dict)}!=ALLOWED: raise ValueError('Must provide exactly two allowlisted files')
    for f in files:
        if set(f)!={'path','content'} or not isinstance(f['content'],str) or not 0<len(f['content'])<30000: raise ValueError('Invalid content')
        if any(x in f['content'] for x in ('subprocess','os.system','eval(','exec(','requests.post','urllib.request','import socket')): raise ValueError('Potentially unsafe code')
    return files

def parse_response(raw):
    obj=json.loads(raw)
    parts=obj['candidates'][0]['content']['parts']
    text=''.join(p.get('text','') for p in parts)
    if text.startswith('```'):
        text=re.sub(r'^```(?:json)?\s*|\s*```$', '',text.strip())
    return validate(json.loads(text))

def generate(key,model,prompt):
    if not MODEL_PATTERN.fullmatch(model): raise ValueError('Invalid model name')
    url=f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
    payload={'contents':[{'role':'user','parts':[{'text':prompt}]}], 'generationConfig':{'temperature':0.1,'responseMimeType':'application/json','maxOutputTokens':8192}}
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={'x-goog-api-key':key,'Content-Type':'application/json'},method='POST')
    try:
        with urllib.request.urlopen(req,timeout=90) as r: raw=r.read(500000)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'Gemini API HTTP {e.code}; check model, free quota and key') from None
    except urllib.error.URLError:
        raise RuntimeError('Gemini API network failure') from None
    return parse_response(raw)

def write_files(files):
    for f in files:
        path=ROOT/f['path'];path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists(): raise ValueError('Refusing overwrite: '+f['path'])
        path.write_text(f['content'],encoding='utf-8')

def main():
    p=argparse.ArgumentParser();p.add_argument('--model',default='gemini-2.5-flash');p.add_argument('--output',default='oda_proposal.json');p.add_argument('--fixture');a=p.parse_args()
    prompt=('Generate exactly two files as JSON object with files array, each having path and content. '
            'Allowed paths: oda/candidates/tick_size_v135b.py and tests/test_tick_size_v135b.py. '
            'Create pure deterministic Python for OKX linear futures tick-size rounding with Decimal; '
            'validate LONG and SHORT brackets, recalculate risk after rounding, reject excess risk, and unit tests. '
            'No network, secrets, exchange orders, subprocess, or changes to existing files. '
            'Output JSON only.')
    if a.fixture: files=parse_response(pathlib.Path(a.fixture).read_bytes())
    else:
        key=os.getenv('GEMINI_API_KEY')
        if not key: raise RuntimeError('GEMINI_API_KEY missing from GitHub Secrets')
        files=generate(key,a.model,prompt)
    write_files(files)
    pathlib.Path(a.output).write_text(json.dumps({'version':'1.3.5B','status':'PROPOSED_NOT_CERTIFIED','files':[f['path'] for f in files]},indent=2))
    print('Generated two allowlisted files; human review required')
if __name__=='__main__': main()
