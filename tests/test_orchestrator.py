import json,pytest
from oda.orchestrator import apply_proposal

def test_allowed(tmp_path):
 p='oda/candidates/tick_size_v135b.py'
 assert apply_proposal(json.dumps({'files':[{'path':p,'content':'x=1\n'}]}),tmp_path)==[p]

def test_forbid_strategy(tmp_path):
 with pytest.raises(ValueError):apply_proposal(json.dumps({'files':[{'path':'strategies.py','content':'pass'}]}),tmp_path)

def test_forbid_overwrite(tmp_path):
 p=tmp_path/'oda/candidates/tick_size_v135b.py';p.parent.mkdir(parents=True);p.write_text('old')
 with pytest.raises(ValueError):apply_proposal(json.dumps({'files':[{'path':'oda/candidates/tick_size_v135b.py','content':'new'}]}),tmp_path)
