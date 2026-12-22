"""Public OKX instrument metadata snapshot; never accesses account credentials."""
import json,requests
from pathlib import Path

def snapshot(output='data/instrument_metadata.json'):
    response=requests.get('https://www.okx.com/api/v5/public/instruments',params={'instType':'SWAP'},timeout=25)
    response.raise_for_status();body=response.json()
    if body.get('code')!='0':raise RuntimeError('OKX public instruments failed')
    wanted={'BTC-USDT-SWAP','ETH-USDT-SWAP','SOL-USDT-SWAP','BNB-USDT-SWAP','OKB-USDT-SWAP'}
    items={i['instId']:{k:i.get(k) for k in ('instId','ctType','ctVal','ctValCcy','lotSz','minSz','tickSz','settleCcy','state')}
           for i in body['data'] if i.get('instId') in wanted and i.get('state')=='live'}
    p=Path(output);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(items,indent=2))
    print('Instrument metadata saved for:',', '.join(items))
    return items
if __name__=='__main__':snapshot()
