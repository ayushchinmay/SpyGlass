"""Local build inventory. Verifies declared files, not rights to distribute a model."""
import argparse
from collections import Counter
from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'data/sg30'


def sha(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def require(value,message):
    if not value:
        raise RuntimeError(message)


def run(build):
    web=ROOT/'frontend'
    site=web/build
    subprocess.run(['node','notices.mjs','--check'],cwd=web,check=True)
    notice=(site/'model/SG3-RESEARCH.txt').read_text(encoding='utf8')
    manifest=json.loads((ROOT/'eval/results/v3-splits.json').read_text(encoding='utf8'))
    covered={'GRADTEX':'elisabeth-pl-pl/GRADTEX','BEEMO':'toloka/beemo','Re3':'Re3-Sci',
             'MAABench':'ming9999/maabench','UltraFeedback':'openbmb/UltraFeedback',
             'OASST':'OpenAssistant/oasst1','SciDet':'SpeedAI-Lab/SciDet-Bench',
             'Ghostbuster':'polsci/ghostbuster-essay-cleaned'}
    for split in ('train','fit','cal'):
        require(covered.keys()>=manifest['parts'][split]['source'].keys(),'New fitting source needs review')
    covered['LocalQwen']='Qwen/Qwen3.5-4B'
    expansion=json.loads((SRC/'strict/strict-splits.json').read_text(encoding='utf8'))
    require(covered.keys()>=expansion['parts']['extra']['source'].keys(),'Review extra fitting sources')
    require(all(link in notice for link in covered.values()),'Missing upstream acknowledgment')
    articles=Counter()
    for part in ('train','cal','test'):
        with (SRC/(part+'.jsonl')).open(encoding='utf8') as f:
            for row in map(json.loads,f):
                if row['source']=='Re3':
                    require(row['doi'] and row['license'].endswith(('/by/3.0/','/by/4.0/')),'Missing paper terms')
                    articles[row['license']]+=1
    approved={'model/spyglass.bin':('model/NOTICE.txt',sha(web/'public/model/spyglass.bin')),
              'dictionary/english-v1.bin':('dictionary/NOTICES.txt',sha(web/'public/dictionary/english-v1.bin'))}
    if (site/'optional-models/maa.bin').exists():
        approved['optional-models/maa.bin']=('optional-models/MODEL_LICENSE.txt',
                                             '852e711b4fe2d054c8f80e546976dd58ce0ef3dcc2f81924662f6184abfe0b1e')
    runtime,=(site/'assets').glob('ort-wasm-*.wasm')
    approved[runtime.relative_to(site).as_posix()]=('THIRD_PARTY_NOTICES.txt',
                                                   'ca319e9539cd0f1e291cf56074760121eaf39650f5dbf84b6e52c07f4b2944ec')
    binaries={}
    for file in sorted(p for p in site.rglob('*') if p.is_file()):
        rel=file.relative_to(site).as_posix()
        if rel in approved:
            terms,expected=approved[rel]
            require((site/terms).is_file() and sha(file)==expected,'Unverified distribution file '+rel)
            binaries[rel]=dict(bytes=file.stat().st_size,notice=terms,sha256=expected)
        else:
            require(file.suffix in ('.js','.mjs','.txt','.html','.woff2','.css','.svg','.webmanifest')
                    or rel=='.nojekyll','Review asset '+rel)
            if file.suffix in ('.js','.html','.mjs'):
                content=file.read_bytes().lower()
                require(not any(k in content for k in (b'@mlc-ai/',b'webllm',b'mlc-llm')), 'Removed runtime reference')
    require(set(binaries)==set(approved),'Missing asset')
    research={}
    for name,folder in [('3A',SRC/'export'),('3B',SRC/'refined/export'),('3C',SRC/'strict/export')]:
        record=json.loads((folder/'manifest.json').read_text())
        policy=json.loads((ROOT/f'eval/results/v3-policy-{name.lower()}.json').read_text())
        require(policy['manifestSha256']==sha(folder/'manifest.json') and
                policy['modelSha256']==sha(folder/'model.onnx') and
                policy['calibrationSha256']==sha(folder/'calibration.json'),'Wrong sensitivity curves')
        require(record['license']=='CC BY-NC 4.0' and record['distribution']=='Local research only','Model terms')
        for k,s in record['files'].items():
            require(sha(folder/k)==s['sha256'] and (folder/k).stat().st_size==s['size'],'Local export changed')
        research[name]=record
    out=dict(packages=len(json.loads((web/'licenses/reviewed.json').read_text())),binaries=binaries,
             fitting_sources=covered,article_versions=articles,research_only=research,
             unknown_assets=[],publication_authorized=False,
             limitations='Build inventory only. No license clearance or redistribution permission is implied.')
    (ROOT/'eval/results/v3-inventory.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8',newline='\n')
    print(len(binaries),'declared binary assets, three research-only manifests, nine fitting sources')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--site',choices=['dist-pages','.qa-paired3'],default='dist-pages')
    run(parser.parse_args().site)
