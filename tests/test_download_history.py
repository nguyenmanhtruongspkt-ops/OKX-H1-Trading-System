import pandas as pd
import pytest
from download_history import fetch,DataError

class FakeSession:
    def __init__(self,rows):self.rows=rows;self.calls=[]
    def get(self,url,params,timeout):
        self.calls.append(params.copy())
        class Resp:
            status_code=200
            def raise_for_status(self):pass
            def __init__(self,data):self.data=data
            def json(self):return {'code':'0','data':self.data}
        after=int(params['after']) if 'after' in params else float('inf')
        return Resp([x for x in self.rows if int(x[0])<after][:100])

def candle(t):return [str(t),'100','102','99','101','10','10','10','1']
def test_pagination_and_confirm():
    step=3600000;now=4*86400000+step*3
    rows=[candle(t) for t in range(0,now,step)][::-1]
    d=fetch(FakeSession(rows),'BTC-USDT-SWAP','1H',1,max_pages=10,delay=0,now_ms=now)
    assert len(d)>=24 and (d.ts.diff().dropna()==step).all()

def test_gap_rejected():
    step=3600000;now=3*86400000
    rows=[candle(t) for t in range(0,now,step) if t!=now-3*step][::-1]
    with pytest.raises(DataError):fetch(FakeSession(rows),'BTC-USDT-SWAP','1H',1,delay=0,now_ms=now)
