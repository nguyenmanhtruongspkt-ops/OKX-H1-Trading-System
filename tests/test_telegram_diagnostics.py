import requests
from notifications import safe_error,text

def test_http_error_sanitized():
    r=requests.Response();r.status_code=400;r.url='https://api.telegram.org/botSECRET/sendMessage'
    e=requests.HTTPError('SECRET',response=r)
    result=safe_error(e)
    assert result['http_status']==400 and 'SECRET' not in str(result)

def test_timeout_sanitized():
    assert safe_error(requests.Timeout('SECRET'))['category']=='TIMEOUT'

def test_three_strategies():
    for name in ('S1','S2','S3'):
        s=dict(strategy=name,symbol='BTC-USDT-SWAP',direction='LONG',setup='TEST',entry=100,stop_loss=99,take_profit=102,rr=2,candle_ts=1,id='test')
        assert name in text(s)
