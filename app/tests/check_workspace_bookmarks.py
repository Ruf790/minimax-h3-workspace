"""Regression: themed dropdowns must not replace workspace tabs between mouse-down and mouse-up."""
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ui=Path(__file__).parents[1]/'ui'
with sync_playwright() as p:
    b=p.chromium.launch(headless=True);page=b.new_page(viewport={'width':1919,'height':1070})
    page.set_default_timeout(8000)
    page.add_init_script("""localStorage.setItem('h3-workspace-tabs',JSON.stringify({tabs:['video','imgedit','qwen','agent'],recent:['video','imgedit','qwen','agent'],pinned:['video'],layouts:[{name:'My layout',tabs:['video','qwen'],recent:['video','qwen'],pinned:['video']}]}));localStorage.setItem('h3-last-view','presets')""")
    def route(r):
        url=r.request.url
        if url.endswith('/ui/accelerated.js'):r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
        elif '/api/status' in url:r.fulfill(json={'online':True,'engine':'external','models':[],'modes':['qwen','ideogram','video'],'setup_done':True,'configured':True})
        elif '/api/' in url:
            if any(x in url for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list']):r.fulfill(json=[])
            elif '/api/llmapi' in url:r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
            elif '/api/reflab/presets' in url:r.fulfill(json={'types':{},'presets':{'character':{},'object':{},'location':{}},'mine':[]})
            else:r.fulfill(json={})
        elif '/ui/' in url:r.fulfill(status=404,body='')
        else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
    page.route('**/*',route);page.goto('http://bookmarks.test',wait_until='domcontentloaded');page.wait_for_timeout(3500);page.evaluate("goTo('presets')")
    btn=page.locator('#openTabs [data-v=qwen] .ot-go');expect(btn).to_be_visible();box=btn.bounding_box()
    page.evaluate("window.originalTab=document.querySelector('#openTabs [data-v=qwen] .ot-go')")
    page.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2);page.mouse.down();page.wait_for_timeout(120)
    assert page.evaluate("window.originalTab===document.querySelector('#openTabs [data-v=qwen] .ot-go')"),"Tab was replaced between down and up"
    page.mouse.up();expect(page.locator('.view.active')).to_have_attribute('id','view-qwen')
    # Open other existing tabs and retain their identity despite non-navigation DOM changes.
    page.evaluate("window.otherTab=document.querySelector('#openTabs [data-v=video] .ot-go');document.querySelector('#view-qwen .studio-dd').classList.add('mock-ordinary-change')")
    page.wait_for_timeout(150)
    assert page.evaluate("window.otherTab===document.querySelector('#openTabs [data-v=video] .ot-go')")
    page.locator('#openTabs [data-v=video] .ot-go').click();expect(page.locator('.view.active')).to_have_attribute('id','view-video')
    page.locator('#openTabs [data-v=agent] .ot-go').click();expect(page.locator('.view.active')).to_have_attribute('id','view-agent')
    page.locator('#openTabs [data-v=qwen] .ot-pin').click();expect(page.locator('#openTabs [data-v=qwen] .ot-pin')).to_have_attribute('aria-pressed','true')
    page.locator('#openTabs [data-v=imgedit] .ot-x').click();expect(page.locator('#openTabs [data-v=imgedit]')).to_have_count(0)
    page.locator('#modeBar [data-go=presets]').click();expect(page.locator('.view.active')).to_have_attribute('id','view-presets')
    page.locator('.workspace-tab-menu summary').click()
    page.locator('.workspace-tab-menu select').select_option('My layout')
    page.locator('[data-layout-load]').click()
    expect(page.locator('#openTabs [data-v=video]')).to_be_visible()
    expect(page.locator('#openTabs [data-v=qwen]')).to_be_visible()
    assert page.evaluate("JSON.parse(localStorage.getItem('h3-workspace-tabs')).layouts[0].name")=='My layout'
    page.locator('#openTabs [data-v=qwen] .ot-go').click();expect(page.locator('.view.active')).to_have_attribute('id','view-qwen')
    b.close()
print("PASS: physical bookmark clicks, stability during pointer-down, pin, close, layout reload and top navigation.")
