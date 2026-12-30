"""Production browser import, offline integration and stratified FP32 parity audit.
All document data and individual predictions stay in the private data directory.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from sg3_cases import cases
from statistics import mean, median
from time import perf_counter

import qa_pages as qa

ROOT = qa.WEB.parent
DATA = ROOT/'data/sg30'
RESULT = ROOT/'eval/results/v3-parity.json'
FILES = ('manifest.json','calibration.json','tokenizer_config.json','tokenizer.json','model.onnx')
RUN = """async ({url,rows,workers})=>{
  const root=new URL('.',document.baseURI).href
  const scope=localStorage.getItem('spyglass-paired:'+root+':active')
  const pool=window.auditPool??=Array.from({length:workers},()=>new Worker(url,{type:'module'}))
  const out=Array(rows.length)
  let next=0
  await Promise.all(pool.map(async w=>{
   while(next<rows.length) {
    const index=next++
    const {text,id}=rows[index]
    out[index]=await new Promise((resolve,reject)=>{
      const start=performance.now()
      w.onerror=()=>reject(Error('Worker crashed'))
      w.onmessage=({data})=>{
        if(data.error) return reject(Error(data.error))
        const {prediction,register,device,windows}=data.result
        resolve({id,score:prediction.score,intensity:prediction.intensity,extentLogit:data.result.logits[0],
          register,device,windows,ms:performance.now()-start})
      }
      w.postMessage({id,scope,root,text,parts:[],wasmOnly:true})
    })
   }
  }))
  return out
}"""


def fingerprint(f):
    with f.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()





def install(page, folder):
    page.get_by_role('button',name='Settings',exact=True).click()
    page.get_by_label('SG-3.0 model files').set_input_files([str(folder/x) for x in FILES])
    page.wait_for_function("""()=>document.body.innerText.includes('Verified for offline use') ||
        !!document.querySelector('.paired-import [role=alert]')""",timeout=120000)
    if not page.locator('input[name=detector][value=paired]').is_checked():
        raise RuntimeError(page.locator('.paired-import').inner_text())


def run_browser(samples, cache, folder, workers):
    worker = next((qa.SITE/'assets').glob('paired.worker-*.js'))
    with qa.site(False) as base, qa.sync_playwright() as p:
        browser=p.chromium.launch(args=['--disable-gpu','--disable-background-networking'])
        ctx=browser.new_context(viewport={'width':1440,'height':950})
        ctx.route('https://**',lambda route:route.abort())
        page=ctx.new_page()
        page.on('pageerror',lambda err: print(str(err)[:200]))
        page.goto(base)
        page.get_by_role('button', name='Offline ready').wait_for()
        page.wait_for_function('!!navigator.serviceWorker.controller')
        install(page,folder)
        ctx.set_offline(True)
        page.reload()
        page.get_by_label('Document text',exact=True).fill(samples[0]['text'])
        page.get_by_role('button',name='Analyze text',exact=True).first.click()
        group=page.get_by_role('group',name='Writing register')
        group.wait_for(timeout=60000)
        for i in (1,2,3,0):
            btn=group.get_by_role('button').nth(i)
            btn.click()
            qa.expect(btn).to_have_attribute('aria-pressed','true',timeout=1200)
        print('Verified import, offline reload, inference and register controls',flush=True)
        url=base+'assets/'+worker.name
        done={x['id'] for x in map(json.loads,cache.read_text().splitlines())} if cache.exists() else set()
        todo=[x for x in samples if x['id'] not in done]
        start=perf_counter()
        with cache.open('a',encoding='utf8') as f:
            for i in range(0,len(todo),10):
                for item in page.evaluate(RUN,dict(url=url,rows=todo[i:i+10],workers=workers)):
                    f.write(json.dumps(item)+'\n')
                    done.add(item['id'])
                f.flush()
                if i%50==0 or len(done)==len(samples):
                    print(len(done),'rows',round(perf_counter()-start,1),'seconds',flush=True)
        browser.close()


def compare(samples,cache,manifest,fp32,output,folder):
    observed={r['id']:r for r in map(json.loads,cache.read_text().splitlines())}
    assert len(observed)==len(samples)==540 and set(observed)=={x['id'] for x in samples}
    with fp32.open(encoding='utf8') as f:
        reference={i:json.loads(line) for i,line in enumerate(f) if i in observed}
    paragraph_ids={}
    if json.loads((folder/'manifest.json').read_text()).get('localization')=='paragraph-v1':
        extra=json.loads((fp32.parent/'paragraphs.json').read_text())
        assert extra['checkpoint']==fingerprint(fp32.parent/'final.safetensors')
        assert extra['test']==fingerprint(DATA/'test.jsonl')
        paragraph_ids=extra['intensity']
        for key,value in paragraph_ids.items():
            reference[int(key)]['intensity']=value
    def metric(k):
        delta=[abs(observed[i][k]-reference[i][k])*100 for i in observed]
        return dict(mean_pp=mean(delta),max_pp=max(delta),passed=mean(delta)<=.5 and max(delta)<=2.5)
    results=dict(n=len(observed), paragraph_cases=len(paragraph_ids), per_register_and_level=45,manifest_sha256=manifest,
                 fp32_sha256=fingerprint(fp32),test_sha256=fingerprint(DATA/'test.jsonl'),
                 backend=Counter(r['device'] for r in observed.values()),
                 median_ms=median(r['ms'] for r in observed.values()),
                 register_changes=sum(reference[i]['register']!=r['register'] for i,r in observed.items()),
                 score=metric('score'), intensity=metric('intensity'))
    policy_path=output.with_name('v3-policy-3c.json')
    if folder.parent.name=='strict':
        policy=json.loads(policy_path.read_text())
        assert policy['manifestSha256']==manifest
        for mode,shifts in policy['modes'].items():
            for records in (observed,reference):
                for r in records.values():
                    shift=shifts[r['register']]
                    z=r['extentLogit'] if 'extentLogit' in r else r['logits'][0]
                    r['adjusted_signal']=r['score']/(r['score']+(1-r['score'])*math.exp(shift))
                    r['adjusted_extent']=1/(1+math.exp(shift-z))
                    r['ring']=max(r['adjusted_signal'],r['adjusted_extent']) if mode=='strict' else r['adjusted_extent']
            results[mode]={k:metric(k) for k in ('adjusted_signal','adjusted_extent','ring')}
    output.write_text(json.dumps(results,indent=2)+'\n',encoding='utf8')
    print(results,flush=True)
    if not (results['score']['passed'] and results['intensity']['passed'] and
            all(m['passed'] for mode in ('strict','balanced','conservative') for m in results.get(mode,{}).values())):
        raise SystemExit(1)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--site',default='dist-pages')
    parser.add_argument('--export',default='export')
    parser.add_argument('--fp32',default='predictions.jsonl')
    parser.add_argument('--result',default=RESULT.name)
    parser.add_argument('--compare-only',action='store_true')
    parser.add_argument('--workers',type=int,default=1,choices=range(1,5))
    args=parser.parse_args()
    qa.SITE=qa.WEB/args.site
    folder=DATA/args.export
    manifest=fingerprint(folder/'manifest.json')
    worker_hash=fingerprint(next((qa.SITE/'assets').glob('paired.worker-*.js')))
    key=hashlib.sha256((manifest+worker_hash+fingerprint(DATA/'test.jsonl')).encode()).hexdigest()
    cache=DATA/('parity-'+key+'.jsonl')
    samples=cases(DATA)
    if json.loads((folder/'manifest.json').read_text()).get('preprocessing')=='clean-v1':
        import sys
        sys.path.insert(0,str(ROOT/'scripts'))
        from sg3_clean import clean
        for row in samples:
            row['text']=clean(row['text'])
    if not args.compare_only:
        run_browser(samples,cache,folder,args.workers)
    compare(samples,cache,manifest,DATA/args.fp32,RESULT.with_name(args.result),folder)
