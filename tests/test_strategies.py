import pandas as pd
from strategies import make,pivots,volume_profile

def test_invalid_sl():assert make('S1','X','LONG',100,101,104,1) is None
def test_rr():assert make('S1','X','LONG',100,99,101,1) is None
def test_pivots_confirmed():
    d=pd.DataFrame({'high':[1,2,3,5,3,2,1],'low':[0,-1,-2,-3,-2,-1,0]})
    assert pivots(d)==([3],[3])
def test_incomplete_profile():
    d=pd.DataFrame({'ts':[0],'open':[1.],'high':[2.],'low':[1.],'close':[1.5],'volume':[5.]})
    assert volume_profile(d,pd.Timestamp('1970-01-01',tz='UTC')) is None
