"""Exercise an actual installed Ollama model with non-private writing.
Run only once GPU training has ended. No model fetches or changes to user settings.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
from time import sleep, perf_counter
from urllib.request import ProxyHandler, build_opener
import qa_pages

from qa_pages import site, sync_playwright, WEB
from qa_paired import install

TEXT = ("Moreover, we decided to examine the library's heating schedule before the winter break. "
        "The caretaker said that the reading room often felt cold when the first visitors arrived. "
        "We placed 3 sensors near the windows and kept the doors closed during the test. "
        "The morning readings were not consistent, so we could not conclude that the schedule caused the problem. "
        "We might need to repeat the test during a colder week. "
        "In the meantime, the caretaker agreed to record the temperature each morning before opening the building.")
DATA = WEB.parent/'data/sg30'


def check(base, model, paired):
    with sync_playwright() as p:
        browser=p.chromium.launch(args=['--disable-gpu','--disable-background-networking'])
        context=browser.new_context(viewport=dict(width=1440,height=960))
        page=context.new_page()
        external=[]
        def monitor(r):
            if not r.url.startswith((base,'http://localhost:11434/','http://localhost:8080/')):
                external.append(r.resource_type)
        context.on('request',monitor)
        page.goto(base)
        btn=lambda label:page.get_by_role('button',name=label,exact=True)
        btn('Offline ready').wait_for()
        page.wait_for_function('!!navigator.serviceWorker.controller')
        if paired:
            install(page,DATA/'export')
        else:
            btn('Settings').click()
        btn('Detect local models').click()
        page.get_by_label('Installed model').select_option(model)
        btn('Test connection').click()
        page.get_by_text('Ollama confirmed local model metadata.',exact=False).wait_for()
        btn('Apply settings').click()
        btn('New').click()
        editor=page.get_by_label('Document text',exact=True)
        editor.fill(TEXT)
        btn('Analyze text').first.click()
        if paired:
            page.get_by_role('group',name='Writing register').wait_for()
        btn('Paraphrase').click()
        result=[]
        for style in ('Creative','Concise','Technical','Academic','Conversational'):
            btn(style).click()
            start=perf_counter()
            btn('Paraphrase text').click()
            delta=page.get_by_test_id('rewrite-delta')
            failure=page.locator('.paraphrase .notice.error:not(.number-warning)')
            delta.or_(failure).first.wait_for(timeout=300000)
            if not delta.count():
                raise ValueError(failure.first.inner_text()[:180])
            candidate=page.locator('.comparison > div').nth(3).text_content()
            assert editor.input_value()==TEXT and candidate and candidate!=TEXT
            accepted=btn('Replace').is_enabled()
            if '3' not in candidate:
                assert not accepted, 'Numeric change passed safeguards'
            row=dict(style=style,before=delta.get_attribute('data-before'),after=delta.get_attribute('data-after'),
                     warning=bool(page.locator('.number-warning').count()),
                     raw_signal='Raw signal' in delta.inner_text(),allowed=accepted,seconds=round(perf_counter()-start,2))
            print(row,flush=True)
            result.append(row)
            (DATA/'live-check.json').write_text(json.dumps(result,indent=2),encoding='utf8')
        btn('Overview').click()
        editor.evaluate("""el=>{el.focus();el.setSelectionRange(0,el.value.indexOf('.')+1);
          el.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:350,clientY:300}))}""")
        btn('Open Humanize').click()
        btn('Humanize selection').click()
        success=page.get_by_text('Selection replaced and re-scanned')
        success.or_(page.get_by_role('alert')).first.wait_for(timeout=155000)
        changed=bool(success.count())
        if changed:
            assert editor.input_value()!=TEXT and editor.input_value().endswith(TEXT[TEXT.index('.')+1:])
            btn('Undo edit').click()
            assert editor.input_value()==TEXT
        else:
            assert editor.input_value()==TEXT
        assert not external,external
        result.append(dict(style='Humanize selection',allowed=changed))
        print(result[-1],flush=True)
        browser.close()
        return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('model')
    parser.add_argument('--paired',action='store_true')
    parser.add_argument('--site',default='dist-pages')
    args=parser.parse_args()
    qa_pages.SITE=WEB/args.site
    with site(False) as base, socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1',11434))==0:
            raise SystemExit('Port already in use. Leaving the existing service untouched.')
        env={**os.environ,'OLLAMA_NO_CLOUD':'1','OLLAMA_NOPRUNE':'1','OLLAMA_HOST':'127.0.0.1:11434',
             'OLLAMA_ORIGINS':base.rstrip('/').removesuffix('/SpyGlass'),'OLLAMA_MAX_LOADED_MODELS':'1'}
        with (DATA/'ollama-smoke.log').open('w') as log:
            proc=subprocess.Popen([shutil.which('ollama'),'serve'],env=env,stdout=log,stderr=subprocess.STDOUT,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:
                for _ in range(40):
                    if proc.poll() is not None:
                        raise RuntimeError('Local server exited')
                    try:
                        with build_opener(ProxyHandler({})).open('http://127.0.0.1:11434/api/tags',timeout=1) as f:
                            models=json.load(f)['models']
                        break
                    except OSError:
                        sleep(.5)
                else:
                    raise RuntimeError('Local service did not start')
                model=next(m for m in models if m['name']==args.model and not m.get('remote_host'))
                results=check(base,args.model,args.paired)
                record=dict(model=args.model,digest=model['digest'],paired=args.paired,checks=results)
                (WEB.parent/'eval/results/v3-local-rewrite.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8')
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=15)
