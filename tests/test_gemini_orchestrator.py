import json,pytest
from oda.gemini_orchestrator import validate,parse_response
FILES=[{'path':'oda/candidates/tick_size_v135b.py','content':'from decimal import Decimal\n'}, {'path':'tests/test_tick_size_v135b.py','content':'def test_example(): assert True\n'}]
def test_valid(): assert len(validate({'files':FILES}))==2
def test_forbidden():
 with pytest.raises(ValueError):validate({'files':[FILES[0],{'path':'strategies.py','content':'pass'}]})
def test_parse():
 response={'candidates':[{'content':{'parts':[{'text':json.dumps({'files':FILES})}]}}]}
 assert len(parse_response(json.dumps(response)))==2
