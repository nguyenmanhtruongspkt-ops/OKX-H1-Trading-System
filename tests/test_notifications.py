from notifications import text

def test_format_three_streams():
    for name in ['S1','S2','S3']:
        x={'strategy':name,'symbol':'BTC-USDT-SWAP','direction':'LONG','setup':'TEST','entry':100,'stop_loss':99,'take_profit':102,'rr':2,'candle_ts':1,'id':name+':1'}
        msg=text(x)
        assert name in msg and 'SL: 99' in msg and 'No order placed' in msg
