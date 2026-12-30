"""Offline settings and register UX. Use --export only with trusted local research files."""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

import qa_pages

WIDTHS = (320, 390, 768, 1440)
FILES = ['manifest.json','model.onnx','tokenizer.json','tokenizer_config.json','calibration.json']


def fits(locator):
    expect(locator).to_be_visible()
    assert locator.evaluate('e => e.scrollWidth <= e.clientWidth + 1'), locator


def check(browser, base, export, captures):
    context = browser.new_context(viewport=dict(width=1440, height=940), reduced_motion='reduce')
    errors, outside = [], []
    page = context.new_page()
    page.set_default_timeout(20_000)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request',lambda req: outside.append(req.method) if not req.url.startswith((base,'data:','blob:')) else None)
    # Observe message counts only. Never record input text or alter worker replies.
    page.add_init_script("""{
      const send=Worker.prototype.postMessage
      window.pairedCalls=0
      Worker.prototype.postMessage=function(...args){
        if (args[0]?.scope?.startsWith('spyglass-paired:')) window.pairedCalls++
        return send.apply(this,args)
      }
    }""")
    page.goto(base)
    btn = lambda name: page.get_by_role('button',name=name,exact=True)
    settings = page.get_by_role('dialog', name='Settings')
    picker = page.get_by_role('group', name='Writing register')
    instant = page.get_by_role('radio', name='Instant Offline')
    paired = page.get_by_role('radio', name='Enhanced Neural')
    btn('Offline ready').wait_for()
    page.wait_for_function('!!navigator.serviceWorker.controller')
    btn('Analysis model settings').click()
    expect(instant).to_be_checked()
    expect(paired).to_be_disabled()
    files = page.get_by_label('SG-3.0 model files')
    files.set_input_files(dict(name='manifest.json',mimeType='application/json',buffer=b'{}'))
    expect(settings.get_by_role('alert')).to_contain_text('Select model.onnx')
    expect(instant).to_be_checked()
    if export:
        settings.get_by_role('button',name='Aggressive (higher false alerts)').click()
        files.set_input_files([export/name for name in FILES])
        expect(paired).to_be_checked(timeout=120_000)
        btn('Apply settings').click()
    else:
        btn('Close').click()
    context.set_offline(True)
    page.reload()
    btn('Offline ready').wait_for()
    btn('Analysis model settings').wait_for()
    if export:
        btn('Analyze text').first.click()
        picker.wait_for(timeout=120_000)
        expect(page.locator('.class-probs meter')).to_have_count(4)
        calls = page.evaluate('window.pairedCalls')
        assert calls > 0
        original = page.locator('.score-gauge').get_attribute('data-score')
    for width in WIDTHS:
        page.set_viewport_size(dict(width=width, height=940))
        if width==390:
            btn('Dark mode').click()
        if width==768:
            btn('Light mode').click()
        if export:
            for label in ['Prompt response','Professional writing','Narrative prose','Auto']:
                picker.get_by_role('button',name=label).click()
                expect(picker.get_by_role('button',name=label)).to_have_attribute('aria-pressed','true')
                if label=='Auto':
                    expect(page.locator('.score-gauge')).to_have_attribute('data-score',original)
                assert page.evaluate("""() => {
                  const {binary,extent}=document.querySelector('.score-area').dataset
                  return +document.querySelector('.score-gauge').dataset.score===Math.max(+binary,+extent)
                }""")
                if label!='Auto':
                    expect(page.locator('.overview')).to_contain_text(label+' calibration')
            assert page.evaluate('window.pairedCalls')==calls
            fits(picker)
        fits(page.locator('.overview'))
        if not export:
            assert page.locator('.engine-bar').evaluate_all('bars => bars.length>0 && bars.every(b=>b.offsetWidth>50)')
        if captures:
            captures.mkdir(parents=True,exist_ok=True)
            page.locator('.overview').screenshot(path=captures/f'overview-{width}.png')
        btn('Analysis model settings').click()
        expect(paired if export else instant).to_be_checked()
        modes=settings.get_by_role('group',name='Sensitivity mode')
        for label,mode in [('Balanced','balanced'),('Conservative','conservative'),('Aggressive (higher false alerts)','strict')]:
            modes.get_by_role('button',name=label).click()
            expect(page.locator('.score-area')).to_have_attribute('data-mode',mode)
        if export:
            assert page.evaluate('window.pairedCalls')==calls
        fits(settings.locator('.drawer-body'))
        if captures:
            settings.screenshot(path=captures/f'settings-{width}.png')
        btn('Licenses & credits').click()
        licenses = page.get_by_role('dialog',name='Licenses & credits')
        fits(licenses.locator('.drawer-body'))
        for href in licenses.locator('a').evaluate_all('a=>a.map(e=>e.href)'):
            assert page.evaluate('async u => (await fetch(u)).ok',href)
        page.keyboard.press('Escape')
        expect(licenses).to_have_count(0)
        expect(settings).to_be_visible()
        btn('Close').click()
        btn('Guide and FAQ').click()
        btn('Models').click()
        page.get_by_text('How do I change the writing register?',exact=False).first.click()
        fits(page.get_by_role('dialog', name='Guide & FAQ'))
        page.keyboard.press('Escape')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        print('Offline model controls',width,'paired' if export else 'instant',flush=True)
    if export:
        btn('Analysis model settings').click()
        instant.check()
        btn('Apply settings').click()
        btn('Analyze text').first.click()
        expect(picker).to_have_count(0)
        btn('Analysis model settings').click()
        btn('Remove SG-3.0').click()
        expect(paired).to_be_disabled()
        expect(instant).to_be_checked()
    assert not errors,errors
    assert not outside,outside
    context.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--build',type=Path,default=qa_pages.SITE)
    parser.add_argument('--export',type=Path)
    parser.add_argument('--captures',type=Path)
    args=parser.parse_args()
    qa_pages.SITE=args.build.resolve()
    with qa_pages.site(False) as url, sync_playwright() as p:
        chrome=p.chromium.launch(args=['--disable-background-networking','--disable-gpu','--disable-features=WebGPU'])
        check(chrome,url,args.export,args.captures)
        chrome.close()
