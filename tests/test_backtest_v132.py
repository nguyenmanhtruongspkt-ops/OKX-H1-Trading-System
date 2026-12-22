import pandas as pd
from backtest import simulate,metrics

def bars(open2=100):
    return pd.DataFrame([dict(ts=i*3600000,open=(open2 if i==1 else 100),high=103 if i!=1 else max(103,open2),low=97 if i!=1 else min(97,open2),close=100,volume=10) for i in range(5)])
def sig(side='LONG'):
    return [dict(strategy='S1',setup='TEST',direction=side,signal_index=0,candle_ts=0,stop_loss=98 if side=='LONG' else 102,take_profit=102 if side=='LONG' else 98)]
def test_same_bar_stop_first():
    t=simulate(bars(),sig(),fee_bps=0,slip_bps=0)
    assert t[0]['reason']=='SL_BOTH' and t[0]['net_r_ex_funding']==-1

def test_gap_stop_at_open():
    t=simulate(bars(96),sig(),fee_bps=0,slip_bps=0)
    assert t==[] # entry beyond stop is rejected instead of falsely counting a fill

def test_next_bar_entry():
    assert simulate(bars(),sig(),fee_bps=0,slip_bps=0)[0]['entry_ts']==3600000

def test_metrics_empty():
    assert metrics([])['trades']==0

def test_short_same_bar_stop_first():
    assert simulate(bars(),sig('SHORT'),fee_bps=0,slip_bps=0)[0]['reason']=='SL_BOTH'
