"""ODA V0.2: bounded AI proposal generator, no shell commands from model."""
import argparse,json,os,pathlib,urllib.request

ROOT=pathlib.Path(__file__).resolve().parents[1]
ALLOWED={'oda/candidates/tick_size_v135b.py','tests/test_tick_size_v135b.py'}
ENDPOINT='https://models.github.ai/inference/chat/completions'

def validate_files(files):
    if not isinstance(files,list) or not files or len(files)>2: raise ValueError('Expected 1-2 files')
    paths=set()
    for item in files:
        if not isinstance(item,dict) or set(item)!={'path','content'}: raise ValueError('Invalid file record')
        path=item['path'];content=item['content']
        if path not in ALLOWED or path in paths or not isinstance(content,str) or len(content)>40000: raise ValueError('Unsafe path/content')
        paths.add(path)
    return files

def request_model(token, model, prompt):
    import urllib.error

    body = json.dumps({
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a cautious Python coding assistant. "
                    "Return ONLY a JSON object containing a files array. "
                    "Do not include markdown."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.1,
        "max_tokens": 6000
    }).encode("utf-8")

    req = urllib.request.Request(
        ENDPOINT,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            status = response.status
            content_type = response.headers.get(
                "Content-Type", ""
            )
            raw = response.read()

    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"GitHub Models HTTP error: {error.code}"
        ) from None

    except urllib.error.URLError as error:
        raise RuntimeError(
            "GitHub Models connection failed"
        ) from None

    if not raw:
        raise RuntimeError(
            f"GitHub Models returned empty response. HTTP {status}"
        )

    if "json" not in content_type.lower():
        raise RuntimeError(
            f"Unexpected Content-Type: {content_type}"
        )

    try:
        data = json.loads(raw.decode("utf-8"))

    except json.JSONDecodeError:
        raise RuntimeError(
            "GitHub Models returned invalid JSON"
        ) from None

    try:
        return data["choices"][0]["message"]["content"]

    except (KeyError, IndexError, TypeError):
        raise RuntimeError(
            "GitHub Models response missing expected fields"
        ) from None

def apply_proposal(raw,root):
    data=json.loads(raw)
    files=validate_files(data['files'])
    for item in files:
        dest=root/item['path'];dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists(): raise ValueError('Refusing overwrite '+item['path'])
        dest.write_text(item['content'],encoding='utf-8')
    return [x['path'] for x in files]

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--model',default='openai/gpt-4.1-mini');ap.add_argument('--output',default='oda_proposal.json');ap.add_argument('--fixture');args=ap.parse_args()
    roadmap=json.loads((ROOT/'oda/roadmap.json').read_text())
    target=roadmap['versions'][0]
    prompt=f"Develop ONLY {target['id']}: {target['objective']}. Acceptance: {target['acceptance']}. Create only two new files: oda/candidates/tick_size_v135b.py and tests/test_tick_size_v135b.py. Code must be deterministic and pure. No imports from exchange clients. Return JSON files array."
    if args.fixture: raw=pathlib.Path(args.fixture).read_text()
    else:
        token=os.environ.get('GH_MODELS_TOKEN')
        if not token: raise RuntimeError('GH_MODELS_TOKEN missing')
        raw=request_model(token,args.model,prompt)
    paths=apply_proposal(raw,ROOT)
    pathlib.Path(args.output).write_text(json.dumps({'version':target['id'],'status':'PROPOSED_NOT_VALIDATED','files':paths},indent=2))
    print('Proposed:',paths)
if __name__=='__main__':main()
