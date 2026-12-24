from pathlib import Path
from playwright.sync_api import sync_playwright, expect
app = Path(__file__).parents[1]
ui=app/'ui'
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1200,'height':800})
    errors=[]
    page.on('pageerror',lambda e:errors.append(e.stack))
    def route(r):
        url=r.request.url
        if url.endswith('/ui/accelerated.js'):
            r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
        elif '/api/' in url:
            if any(x in url for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs']):r.fulfill(json=[])
            elif '/api/status' in url:r.fulfill(json={'online':False,'engine':'external','models':[],'modes':[],'setup_done':True,'configured':True})
            elif '/api/llmapi' in url:r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
            elif '/api/reflab/presets' in url:r.fulfill(json={'types':{},'presets':{'character':{},'object':{},'location':{}},'mine':[]})
            else:r.fulfill(json={})
        elif '/ui/' in url:r.fulfill(status=404,body='')
        else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
    page.set_default_timeout(8000)
    page.route('**/*',route)
    page.goto('http://dialog.test/',wait_until='domcontentloaded')
    page.wait_for_function('MEM.ready')
    print('UI initialized',flush=True)
    page.evaluate("""() => {window.paletteCalls=[];window.pywebview={api:{set_dialog_theme:(colors,zoom)=>{paletteCalls.push({colors,zoom});return Promise.resolve({ok:true});}}};document.documentElement.dataset.theme='night';syncNativeDialogTheme();window.answer=null;askYes('Сохранить изменения?','Сохранить','Проект').then(x=>window.answer=x)}""")
    expect(page.locator('dialog.workspace-question')).to_be_visible()
    print('dialog visible',flush=True)
    assert page.evaluate('paletteCalls.at(-1).colors.accent')=='#2fb5a8'
    expect(page.locator('dialog.workspace-question [data-n]')).to_be_focused()
    page.keyboard.press('Escape')
    page.wait_for_function('window.answer===false')
    expect(page.locator('dialog.workspace-question')).to_have_count(0)
    page.evaluate("window.answer=null;askYes('Сохранить изменения?','Сохранить','Проект').then(x=>window.answer=x);undefined")
    page.locator('dialog.workspace-question [data-y]').click()
    page.wait_for_function('window.answer===true')
    page.evaluate("window.answer=null;const d=document.createElement('dialog');d.id='parentTest';d.textContent='Основной диалог';document.body.append(d);d.showModal();askYes('Заменить?','Заменить').then(x=>window.answer=x);undefined")
    page.locator('dialog.workspace-question [data-n]').click()
    page.wait_for_function('window.answer===false')
    expect(page.locator('#parentTest')).to_be_visible()
    page.evaluate("$('#parentTest').close();$('#parentTest').remove();window.answer=null;askText('Полный путь','G:/Models','Папка','Сохранить').then(x=>window.answer=x);undefined")
    page.locator('dialog.workspace-question input').fill('D:/Models')
    page.locator('dialog.workspace-question [data-y]').click()
    page.wait_for_function("window.answer==='D:/Models'")
    assert not errors,errors
    browser.close()
print('PASS: web theme, cancel/Escape, confirm, nested modal, path input')
