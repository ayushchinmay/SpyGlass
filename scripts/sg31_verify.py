"""Create a local verification record from a full test suite and declared-license inventory."""
from pathlib import Path
import json
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

from sg31_inventory import inventory,read,ROOT,sha


def main():
    work=ROOT/'data/sg31'
    inventory()
    invfile=ROOT/'eval/results/v31-inventory.json'
    record=read(invfile)
    name='qa-'+uuid.uuid4().hex[:10]
    xml=work/(name+'.xml')
    result=subprocess.run([sys.executable,'-m','pytest','-q','tests','-p','no:cacheprovider',
                         '--basetemp='+str(work/name),'--junitxml='+str(xml)],cwd=ROOT,check=False)
    suites=list(ET.parse(xml).getroot().iter('testsuite'))
    counts={name:sum(int(s.get(name,'0')) for s in suites) for name in ('tests','errors','failures','skipped')}
    total=counts['tests']
    passed=total-sum(counts[k] for k in ('errors','failures','skipped'))
    if not total or (passed==total and result.returncode):
        raise ValueError('Invalid test run')
    verify=dict(python=dict(total=total,passed=passed,xml_sha256=sha(xml)),
                licenses=dict(checked=record['checked'],undeclared=record['undeclared'],inventory_sha256=sha(invfile)))
    (work/'verification.json').write_text(json.dumps(verify,indent=2)+'\n',encoding='utf8',newline='\n')
    if result.returncode or total!=passed or record['undeclared']:raise SystemExit(1)


if __name__=='__main__':main()
