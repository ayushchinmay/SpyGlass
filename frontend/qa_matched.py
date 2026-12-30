"""Verify the static launcher's browser decisions, source masking and mode setting."""
import json
from functools import partial
from pathlib import Path
import sys
from threading import Thread
from http.server import ThreadingHTTPServer

from qa_paired import install
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.preview_v3 import HOST, Preview, SITE

DATA=ROOT/'data/sg30'
RESULTS=ROOT/'eval/results'
def check(browser,base):
    ctx=browser.new_context(viewport={'width':1366,'height':930})
    ctx.route('https://**',lambda route:route.abort())
    page=ctx.new_page()
    page.set_default_timeout(90_000)
    page.goto(base)
    btn=lambda name:page.get_by_role('button',name=name,exact=True)
    btn('Offline ready').wait_for()
    page.wait_for_function('!!navigator.serviceWorker.controller')
    card=page.locator('.score-area')
    expect(card).to_have_attribute('data-mode','strict')
    def scan(text):
        btn('New').click()
        page.get_by_label('Document text',exact=True).fill(text)
        btn('Analyze text').first.click()
        card.wait_for()
        expect(card).to_have_attribute('data-mode','strict')
        values=card.evaluate("""e=>({score:+e.dataset.binary,extent:+e.dataset.extent,
            verdict:e.querySelector('h2').textContent,ring:+e.querySelector('.score-gauge').dataset.score})""")
        assert values['ring']==max(values['score'],values['extent'])
        return values
    screens=json.loads((DATA/'screens.json').read_text(encoding='utf8'))
    instant={r['id']:scan(r['text']) for r in screens}
    assert instant['S04']==instant['S05']
    assert instant['S02']['ring']>=.35 and instant['S03']['ring']>=.65
    assert instant['S01']==scan(screens[0]['text']+'\n\nSource: https://example.org/text\nmail@example.org')
    install(page,DATA/'strict/export')
    ctx.set_offline(True)
    page.reload()
    page.get_by_role('group',name='Writing register').wait_for()
    matches=json.loads((RESULTS/'v3-comparison.json').read_text(encoding='utf8'))['results']
    records=[]
    labels=['Human Written','Lightly AI-Assisted','Moderately AI-Assisted','AI-Generated']
    for sample,expected in zip(json.loads((DATA/'blind.json').read_text(encoding='utf8')),matches,strict=True):
        assert sample['id']==expected['id']
        result=scan(sample['text'])
        result['id']=sample['id']
        result['same_verdict']=labels[expected['strict']['3C']['label']]==result['verdict']
        records.append(result)
    observed=dict(instant=instant,paired=records,offline=True,controls='URL, source line and email',matched=sum(r['same_verdict'] for r in records))
    (RESULTS/'v3-browser-comparison.json').write_text(json.dumps(observed,indent=2)+'\n',encoding='utf8',newline='\n')
    print('FP32 matching browser verdicts',observed['matched'],'of',len(records))
    ctx.close()


if __name__=='__main__':
    with ThreadingHTTPServer((HOST,0),partial(Preview,directory=str(SITE))) as server, sync_playwright() as pw:
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            browser=pw.chromium.launch(args=['--disable-gpu','--disable-background-networking'])
            check(browser,f'http://{HOST}:{server.server_port}/')
            browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=3)
