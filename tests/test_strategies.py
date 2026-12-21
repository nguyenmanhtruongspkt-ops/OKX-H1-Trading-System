import pandas as pd
from strategies import signal,pivots,volume_profile

def test_invalid_sl():
    df=pd.DataFrame({"ts":[100]})
    assert signal("S1","X","LONG",100,101,104,df) is None

def test_rr():
    df=pd.DataFrame({"ts":[100]})
    assert signal("S1","X","LONG",100,99,101,df) is None

def test_pivot_requires_right_bars():
    d=pd.DataFrame({"high":[1,2,3,5,3,2,1],"low":[0,-1,-2,-3,-2,-1,0]})
    hi,lo=pivots(d)
    assert hi==[3] and lo==[3]

def test_empty_profile():
    assert volume_profile(pd.DataFrame()) is None
