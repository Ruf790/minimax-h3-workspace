"""Voice Lab repair button and completion using mocked APIs, no real engine or models."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
ui=Path(__file__).parents[1]/'ui'
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page()
    page.set_default_timeout(8000)
    calls=[]
    errors=[]
    ready=False
    path=r'D:\ComfyUI\models\tts\chatterbox\chatterbox'
    opened=[]
    page.on('pageerror',lambda e:errors.append(e.stack))
    def route(r):
        global ready
        url=r.request.url
        if url.endswith('/ui/accelerated.js'):
            r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
        elif '/api/models/location' in url:
            opened.append(r.request.post_data_json);r.fulfill(json={'ok':True,'folder':path})
        elif '/api/voice/vc/repair' in url:
            if r.request.method=='POST':
                assert r.request.post_data_json['path']==path
                calls.append('repair')
                ready=True
                r.fulfill(json={'ok':True,'missing':[]})
            else:r.fulfill(json={'downloading':False})
        elif '/api/voice/status' in url:
            r.fulfill(json={'ready':True,'vc':True,'model':'OmniVoice','models':['OmniVoice'],'downloaded':True,'drama3':{'ready':False},'vc_files':{'known':True,'path':path,'ready':ready,'missing':[] if ready else ['ve.safetensors','s3gen.safetensors']}})
        elif '/api/' in url:
            if any(x in url for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list','/api/voice/takes','/api/voice/saved']):r.fulfill(json=[])
            elif '/api/status' in url:r.fulfill(json={'online':False,'engine':'external','models':[],'modes':[],'setup_done':True,'configured':True})
            elif '/api/llmapi' in url:r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
            elif '/api/reflab/presets' in url:r.fulfill(json={'types':{},'presets':{'character':{},'object':{},'location':{}},'mine':[]})
            else:r.fulfill(json={})
        elif '/ui/' in url:r.fulfill(status=404,body='')
        else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
    page.route('**/*',route)
    page.goto('http://voice-repair.test/',wait_until='domcontentloaded')
    page.wait_for_timeout(3500)
    page.evaluate("goTo('voicelab')")
    v=page.locator('#view-voicelab')
    v.get_by_role('button',name='Своя интонация').click()
    expect(v.get_by_text('Неполный комплект Chatterbox',exact=True)).to_be_visible()
    expect(v.get_by_text('ve.safetensors',exact=False)).to_be_visible()
    expect(v.locator('#vlGo')).to_be_disabled()
    expect(v.get_by_text(path,exact=True)).to_be_visible()
    v.locator('#vlVcFolder').click()
    page.wait_for_timeout(100)
    assert opened==[{'kind':'chatterbox','open':True}]
    v.get_by_role('button',name='Докачать недостающие файлы').click()
    expect(page.locator('.modal').filter(has_text='Докачать только')).to_contain_text(path)
    page.locator('.modal').filter(has_text='Докачать только').get_by_role('button',name='Отмена').click()
    assert not calls
    v.get_by_role('button',name='Докачать недостающие файлы').click()
    page.locator('.modal').filter(has_text='Докачать только').get_by_role('button',name='Докачать',exact=True).click()
    expect(v.get_by_text('✓ Комплект Chatterbox проверен.',exact=True)).to_be_visible()
    expect(v.locator('#vlGo')).to_be_enabled()
    assert calls==['repair']
    expect(v.get_by_text(path,exact=True)).to_be_visible()
    v.get_by_role('button',name='Новый голос').click()
    assert v.locator('#vlRepairVc').count()==0
    assert not errors,errors
    browser.close()
print('PASS: Voice Lab shows missing files, disables conversion, confirms repair, restores generation and leaves other tabs untouched.')
