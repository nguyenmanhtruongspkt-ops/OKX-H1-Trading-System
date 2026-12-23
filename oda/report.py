"""Summarize a test run for the OKX development agent. No trading actions."""
import argparse,json,pathlib,xml.etree.ElementTree as ET

def build_report(junit,version,sha,run_id):
    root=ET.parse(junit).getroot()
    suites=[root] if root.tag=='testsuite' else list(root.findall('testsuite'))
    def number(k): return sum(int(s.attrib.get(k,0)) for s in suites)
    return {'version':version,'commit_sha':sha,'run_id':run_id,
            'tests':number('tests'),'failures':number('failures'),
            'errors':number('errors'),'skipped':number('skipped'),
            'status':'PASS' if number('failures')+number('errors')==0 and number('tests')>0 else 'FAIL'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--junit',required=True);p.add_argument('--version',required=True);p.add_argument('--sha',required=True);p.add_argument('--run-id',required=True);p.add_argument('--output',default='oda_report.json');a=p.parse_args()
    result=build_report(a.junit,a.version,a.sha,a.run_id)
    pathlib.Path(a.output).write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
