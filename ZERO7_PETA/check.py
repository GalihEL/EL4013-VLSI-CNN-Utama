from pathlib import Path
from playwright.sync_api import sync_playwright
import json
base=Path(__file__).resolve().parent
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
    page=browser.new_page(viewport={'width':1366,'height':880})
    err=[]
    page.on('pageerror',lambda e:err.append(str(e)))
    page.goto((base/'Peta_ZERO7.html').as_uri())
    print('errors',err,flush=True)
    assert not err
    modes=page.evaluate('''()=>[0,1].map(m=>{let g=cache[m]=compute(m);return {bin:g.bin,dir:g.dir,mismatch:g.bad}})''')
    print(modes,flush=True)
    assert modes==[dict(bin=6,dir=0,mismatch=0),dict(bin=2,dir=3,mismatch=0)]
    print(page.evaluate('''()=>steps.map(s=>[s[0],cells.filter(c=>c.join(" ").toLowerCase().includes(s[8].toLowerCase())).length])'''),flush=True)
    page.evaluate('()=>{go(3);selectCell(cells.findIndex(c=>c[1]==="DSP48E1"));net(pins[byCell[focusID][0]][3],0)}')
    assert page.locator('#netBox table').count()
    page.evaluate('()=>showCode("z128_restore",46,112)')
    assert page.locator('#rtl span.sel').count()>0
    page.evaluate('()=>go(0)')
    page.locator('#diagram g[role=button]').nth(10).click()
    assert 'Konvolusi' in page.locator('#detail').inner_text()
    page.locator('#detail button').nth(1).click()
    assert '72 sel' in page.locator('#found').inner_text()
    page.evaluate('()=>{stage=0;go(1)}')
    page.locator('button',has_text='1 · Deblur').click()
    assert '16.384 / 16.384' in page.locator('#match').inner_text()
    page.locator('button',has_text='L2').first.click()
    page.locator('select').first.select_option('7')
    page.locator('#before').click()
    page.evaluate('()=>{mode=0;layer=3;xx=64;yy=64}')
    for width in (1366,390):
        page.set_viewport_size({'width':width,'height':870})
        for i in range(6):
            page.evaluate('i=>go(i)',i)
            overflow=page.evaluate('document.documentElement.scrollWidth-innerWidth')
            print(width,i,overflow)
            if i in (0,1) and width==1366:
                page.screenshot(path=str(base/f'docs/evidence/screen{i}.png'))
            assert overflow<=1
    assert not err,err
    (base/'docs/evidence/browser.json').write_text(json.dumps({'modes':modes,'pages':6,'widths':[1366,390],'page_errors':err,'net_navigation':'OK'},indent=2))
    browser.close()

