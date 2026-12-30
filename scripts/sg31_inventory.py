"""Offline declaration and integrity checks. No redistribution or legal clearance implied."""
import json
import os
from importlib import metadata
from pathlib import Path
from sg3_licenses import run as browser_inventory, ROOT, sha, require


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def package(dist):
    m=dist.metadata
    declaration=m.get('License-Expression') or m.get('License') or ', '.join(
        c for c in m.get_all('Classifier',[]) if c.startswith('License ::'))
    require(declaration,f"Undeclared license for {m['Name']}")
    return dict(version=dist.version,license=declaration.splitlines()[0] if len(declaration)<200
                else 'See bundled multi-component notice in distribution metadata',
                license_metadata_sha256=__import__('hashlib').sha256(declaration.encode()).hexdigest())


def inventory():
    results=ROOT/'eval/results'
    work=ROOT/'data/sg31'
    browser_inventory('dist-pages')
    prior=read(results/'v3-inventory.json')
    require(prior['unknown_assets']==[],'Review browser binaries')
    source=read(results/'v31-mirrors.json')['training']
    require(sha(work/'train.jsonl')==source['sha256'],'Changed training source')
    used=set(source['source'])
    require(used<=prior['fitting_sources'].keys(),'Training sources missing from credits')
    with (work/'train.jsonl').open(encoding='utf8') as f:
        for row in map(json.loads,f):
            if row['source']=='Re3':
                require(row['doi'] and row['license'].endswith(('/by/3.0/','/by/4.0/')),'Missing credit')
    terms=ROOT/'docs/V3_1_MODEL_LICENSE.md'
    notice=terms.read_text(encoding='utf8')
    teachers={'desklib/ai-text-detector-v1.01':'MIT','fakespot-ai/roberta-base-ai-text-detection-v1':'Apache 2.0',
              'microsoft/deberta-v3-xsmall':'MIT','Qwen/Qwen3.5-4B':'Apache 2.0'}
    for name,license in teachers.items():
        require(any(name in line and license in line for line in notice.splitlines()),'Missing teacher notice '+name)
    require('license: apache-2.0' in (work/'fakespot/README.md').read_text(encoding='utf8'),'Fakespot terms')
    for file in ['local/model.json','desklib/config.json']:
        require('CC BY-NC 4.0' in read(work/file)['license'],'Missing research designation')
    model=read(results/'v31-fit.json')
    require(model['model_sha256']==sha(work/'local/model.json'),'Unexpected stack')
    for f,expected in model['lineage'].items():
        require(sha(ROOT/f)==expected,'Changed input '+f)
    packages={d.metadata['Name']:package(d) for d in metadata.distributions()}
    version=read(work/'desklib/training.json')['torch']
    if version!=packages['torch']['version']:
        cuda=next(d for d in metadata.distributions(path=[os.environ['SG3_TORCH_SITE']]) if d.name=='torch')
        require(version==cuda.version,'GPU training wheel mismatch')
        packages['torch (local CUDA training wheel)']=package(cuda)
    report=dict(packages=dict(sorted(packages.items())),browser_packages=prior['packages'],
                browser_binaries=len(prior['binaries']),fitting_sources=sorted(used),
                teacher_declarations=teachers,model_notice_sha256=sha(terms),
                undeclared=0,checked=len(packages)+len(teachers)+prior['packages']+len(prior['binaries'])+len(used),
                publication_authorized=False,scope='Declared licenses, source notices and binary inventory only. '
                'No Python wheels, corpus text, model weights or desktop runtimes distributed.')
    (results/'v31-inventory.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')
    print('Declared:',report['checked'],'including',len(packages),'Python distributions')


if __name__=='__main__':
    inventory()
