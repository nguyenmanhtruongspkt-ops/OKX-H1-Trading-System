import csv,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit_v134 import audit

def test_empty(tmp_path):
    codes={x['code'] for x in audit(tmp_path)['findings']}
    assert {'MISSING_REPORT','MISSING_TRADES'} <= codes

def test_bad_order(tmp_path):
    p=tmp_path/'trades.csv'
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['signal_ts','entry_ts','exit_ts','entry','sl','tp','quantity_base_proxy','net_r_ex_funding','direction','strategy']);w.writeheader();w.writerow(dict(signal_ts=2,entry_ts=1,exit_ts=3,entry=10,sl=9,tp=11,quantity_base_proxy=1,net_r_ex_funding=1,direction='LONG',strategy='S1'))
    assert 'TIME_ORDER' in {x['code'] for x in audit(tmp_path)['findings']}
