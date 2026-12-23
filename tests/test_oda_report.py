from oda.report import build_report

def test_pass(tmp_path):
 p=tmp_path/'junit.xml';p.write_text('<testsuite tests="2" failures="0" errors="0" skipped="0"/>')
 assert build_report(p,'1.3.5B','abc','42')['status']=='PASS'
def test_fail(tmp_path):
 p=tmp_path/'junit.xml';p.write_text('<testsuite tests="2" failures="1" errors="0" skipped="0"/>')
 assert build_report(p,'1.3.5B','abc','42')['status']=='FAIL'
