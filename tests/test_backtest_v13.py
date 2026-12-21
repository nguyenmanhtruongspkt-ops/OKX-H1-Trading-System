import pandas as pd
from backtest import simulate,metrics

def sample():
    return pd.DataFrame([{'ts':i*3600000,'open':100,'high':103,'low':97,'close':100,'volume':10} for i in range(5)])
def sig():
    return [{'strategy':'S1','setup':'TEST','direction':'LONG','signal_index':0,'candle_ts':0,'stop_loss':98,'take_profit':102}]
def test_stop_first_same_bar():
    t=simulate(sample(),sig(),fee_bps=0,slip_bps=0)
    assert len(t)==1 and t[0]['reason']=='SL' and t[0]['net_r_ex_funding']==-1

def test_no_future_entry():
    t=simulate(sample(),sig(),fee_bps=0,slip_bps=0)
    assert t[0]['entry_ts']==3600000

def test_empty_metrics():
    assert metrics([])['trades']==0
