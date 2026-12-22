"""V1.3.4 regression tests against existing strategies.py and backtest.py."""
import numpy as np
import pandas as pd
import pytest
from strategies import s1, s2, s3, volume_profile
from backtest import simulate, detect

HOUR = 3_600_000
M5 = 300_000
BASE = 1_700_000_000_000 // HOUR * HOUR


def candles(n=320):
    i = np.arange(n)
    close = 100 + .025*i + 2*np.sin(i/7)
    op = close - .2
    return pd.DataFrame({'ts':BASE+i*HOUR,'open':op,'high':np.maximum(op,close)+1,
                         'low':np.minimum(op,close)-1,'close':close,'volume':100+10*np.sin(i/3)})


def m5_day(day):
    ts = day + np.arange(288)*M5
    return pd.DataFrame({'ts':ts,'open':100.,'high':101.,'low':99.,'close':100.,'volume':10.})


def test_s1_s2_prefix_invariance():
    h=candles()
    prefix=h.iloc[:270].copy()
    future=h.iloc[270:].copy()
    future.loc[:,'high'] *= 3
    future.loc[:,'low'] *= .3
    for fn in (s1,s2):
        expected=fn(prefix)[0]
        assert fn(pd.concat([prefix,future],ignore_index=True).iloc[:270])[0] == expected


def test_s3_future_m5_is_excluded_by_detector(monkeypatch):
    # Spy on S3's input in detect; no M5 candle may close after signal H1 close.
    import backtest
    h=candles(255)
    m=pd.DataFrame({'ts':BASE+np.arange(3100)*M5,'open':100.,'high':101.,'low':99.,'close':100.,'volume':10.})
    observed=[]
    def spy(hist, available):
        cutoff=int(hist.ts.iloc[-1])+HOUR
        assert (available.ts+M5 <= cutoff).all()
        observed.append(cutoff)
        return [],[],None
    monkeypatch.setattr(backtest,'s1',lambda h:([],[]))
    monkeypatch.setattr(backtest,'s2',lambda h:([],[]))
    monkeypatch.setattr(backtest,'s3',spy)
    backtest.detect(h,m,aligned=False)
    assert observed


def test_profile_uses_only_reference_day():
    day=(BASE//86_400_000)*86_400_000
    prior=m5_day(day)
    later=m5_day(day+86_400_000)
    later.loc[:,'high']=500
    later.loc[:,'low']=400
    later.loc[:,'close']=450
    ref=pd.Timestamp(day,unit='ms',tz='UTC')
    assert volume_profile(prior,ref)==volume_profile(pd.concat([prior,later],ignore_index=True),ref)


def sig(index,stop,target,direction='LONG'):
    return {'signal_index':index,'strategy':'S1','setup':'TEST','direction':direction,
            'stop_loss':stop,'take_profit':target,'candle_ts':int(BASE+index*HOUR)}


def test_same_bar_stop_and_target_is_stop_first():
    h=candles(12)
    h.loc[2,['open','high','low','close']]=[100,110,90,100]
    h.loc[1,'close']=100
    t=simulate(h,[sig(1,95,105)],fee_bps=0,slip_bps=0)
    assert len(t)==1 and t[0]['reason']=='SL_BOTH' and t[0]['net_r_ex_funding']<0


def test_stop_gap_fills_at_worse_open():
    h = candles(12)

    # Entry at the next candle open
    h.loc[2, ['open', 'high', 'low', 'close']] = [
        100, 102, 99, 101
    ]

    # Price gaps below SL after the position is open
    h.loc[3, ['open', 'high', 'low', 'close']] = [
        90, 92, 89, 91
    ]

    t = simulate(
        h,
        [sig(1, 95, 105)],
        fee_bps=0,
        slip_bps=0
    )

    assert len(t) == 1
    assert t[0]['reason'] == 'SL_GAP'
    assert t[0]['exit'] == 90



def test_fees_reduce_net_result():
    h=candles(12)
    h.loc[2,['open','high','low','close']]=[100,106,99,105]
    a=simulate(h,[sig(1,95,105)],fee_bps=0,slip_bps=0)
    b=simulate(h,[sig(1,95,105)],fee_bps=5,slip_bps=0)
    assert len(a)==len(b)==1
    assert b[0]['net_usdt_ex_funding'] < a[0]['net_usdt_ex_funding']
