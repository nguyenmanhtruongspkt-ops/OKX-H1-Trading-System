import pandas as pd
from diagnostics_v133 import summarize_trades,audit_contracts,s2_stages

def test_empty_s2():
    n=90
    h=pd.DataFrame({'ts':[i*3600000 for i in range(n)],'open':[100.]*n,'high':[101.]*n,'low':[99.]*n,'close':[100.]*n,'volume':[10.]*n})
    result=s2_stages(h)
    assert result['sweeps']==0 and result['confirmed_signals']==0

def test_setup_summary(tmp_path):
    f=tmp_path/'trades.csv'
    pd.DataFrame([{'strategy':'S1','setup':'BREAKOUT','net_r_ex_funding':2,'fees_usdt':.1},
                  {'strategy':'S1','setup':'BREAKOUT','net_r_ex_funding':-1,'fees_usdt':.1}]).to_csv(f,index=False)
    x=summarize_trades(f)
    assert x[0]['trades']==2 and x[0]['profit_factor_ex_funding']==2

def test_contract_minimum(tmp_path):
    f=tmp_path/'trades.csv'
    pd.DataFrame([{'quantity_base_proxy':.0001}]).to_csv(f,index=False)
    info={'BTC-USDT-SWAP':{'ctType':'linear','ctVal':'0.01','lotSz':'1','minSz':'1'}}
    x=audit_contracts(info,'BTC-USDT-SWAP',f)
    assert x['trades_below_minimum_contracts']==1
