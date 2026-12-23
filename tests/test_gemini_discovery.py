from oda import gemini_discovery as gd

def test_filter_and_pagination(monkeypatch):
 def fake(url,key,payload=None):
  if 'pageToken=' in url: return {'models':[{'name':'models/b','supportedGenerationMethods':['generateContent']}]}
  return {'models':[{'name':'models/a','supportedGenerationMethods':['embedContent']},{'name':'models/c','supportedGenerationMethods':['generateContent']}],'nextPageToken':'next'}
 monkeypatch.setattr(gd,'call',fake)
 assert [m['name'] for m in gd.list_models('fake')]==['models/c','models/b']
