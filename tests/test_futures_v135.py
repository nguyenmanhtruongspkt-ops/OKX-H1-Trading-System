from futures_v135 import floor_step,process
META={'ctVal':'0.01','lotSz':'1','minSz':'1','tickSz':'0.01'}
T={'direction':'LONG','entry':'100','exit':'105','sl':'95','entry_ts':'1000','exit_ts':'2000','quantity_base_proxy':'0.35','fees_usdt':'0.035'}
def test_rounding(): assert str(floor_step('1.29','0.1'))=='1.2'
def test_contract_and_margin():
 r=process([T],META)[0]
 assert r['contracts']=='35' and r['feasible'] and r['funding_usdt'] is None
def test_funding_direction():
 r=process([T],META,funding=[(1500,__import__('decimal').Decimal('0.001'))])[0]
 assert float(r['funding_usdt'])<0
def test_insufficient_margin():
 r=process([T],META,capital=350,risk=.5,leverage=1)[0]
 assert not r['feasible']
