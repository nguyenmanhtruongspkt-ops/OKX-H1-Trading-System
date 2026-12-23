from oda.models_diagnostic import probe

def test_no_token():
 assert probe('', 'any')['reason']=='MISSING_TOKEN'
