from pathlib import Path
from playwright.sync_api import sync_playwright, expect
app = Path(__file__).parents[1]
ui=app/'ui'
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1200,'height':800})
    errors=[]
    page.on('pageerror',lambda e:errors.append(e.stack))
    profiles=[{'id':'am','name':'AnyModel','svc':'anymodel','url':'https://anymodel.org/v1','model':'cx/gpt-old','has_key':True},{'id':'tk','name':'Tokenator','svc':'tokenator','url':'https://api.tokenator.top/v1','model':'tk/gpt','has_key':True}]
    state={'current':'am','on':True,'local':'gemma'}
    services={'anymodel':{'title':'AnyModel','url':'https://anymodel.org/v1','model':'','keyurl':'https://anymodel.org/'},'tokenator':{'title':'Tokenator','url':'https://api.tokenator.top/v1','model':'','keyurl':'https://tokenator.top/'},'openrouter':{'title':'OpenRouter','url':'https://openrouter.ai/api/v1','model':'','keyurl':''},'other':{'title':'Другой сервис','url':'','model':'','keyurl':''}}
    calls=[]
    def cfg():return {'on':state['on'],'current':state['current'],'ready':True,'profiles':profiles,'services':services}
    def route(r):
        url=r.request.url
        if url.endswith('/api/llmapi/models'):
            b=r.request.post_data_json;calls.append(('models',b))
            rows=[{'id':'cx/gpt-old','name':'GPT old'},{'id':'cx/gpt-new','name':'GPT new'}] if b['svc']=='anymodel' else [{'id':'tk/gpt','name':'GPT'},{'id':'tk/claude','name':'Claude'}]
            r.fulfill(json={'ok':True,'models':rows})
        elif url.endswith('/api/llmapi'):
            if r.request.method=='POST':
                b=r.request.post_data_json;calls.append(('save',b))
                if b.get('on') is False:state['on']=False
                elif 'select' in b:
                    state['current']=b['select'];state['on']=state['on'] or b.get('enable') is True
                elif 'select_model' in b:
                    state['current']=b['id'];next(x for x in profiles if x['id']==b['id'])['model']=b['select_model']
                elif 'svc' in b:
                    entry={'id':b.get('id') or 'new','name':b.get('name') or 'New','svc':b['svc'],'model':b['model'],'url':b['url'],'has_key':True}
                    prev=next((x for x in profiles if x['id']==entry['id']),None)
                    if prev:prev.update(entry)
                    else:profiles.append(entry)
                    state['current']=entry['id']
            r.fulfill(json=cfg())
        elif url.endswith('/ui/accelerated.js'):
            r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
        elif '/api/' in url:
            if any(x in url for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs']):r.fulfill(json=[])
            elif '/api/agent/status' in url:r.fulfill(json={'skills':[],'installed':True,'title':'Gemma 4' if state['local']=='gemma' else 'Qwen 3','variant':state['local'],'variants':[{'key':'gemma','title':'Gemma 4','have':True,'size':7000000000,'current':state['local']=='gemma','fits':True},{'key':'qwen','title':'Qwen 3','have':True,'size':4000000000,'current':state['local']=='qwen','fits':True}],'candidates':[],'speech_ready':False,'speech_size':200000000,'speech':{},'dir_chosen':True,'dir':'G:/H3Assistant','managed':False})
            elif url.endswith('/api/agent/variant'):
                state['local']=r.request.post_data_json['variant'];calls.append(('local',r.request.post_data_json));r.fulfill(json={'ok':True})
            elif url.endswith('/api/agent/install'):
                calls.append(('install',r.request.post_data_json));r.fulfill(json={'ok':True})
            elif '/api/agent/chats' in url or url.endswith('/api/projects'):r.fulfill(json=[])
            elif '/api/status' in url:r.fulfill(json={'online':False,'engine':'external','models':[],'modes':[],'setup_done':True,'configured':True})
            elif '/api/reflab/presets' in url:r.fulfill(json={'types':{},'presets':{'character':{},'object':{},'location':{}},'mine':[]})
            else:r.fulfill(json={})
        elif '/ui/' in url:r.fulfill(status=404,body='')
        else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
    page.set_default_timeout(8000)
    page.route('**/*',route)
    page.goto('http://dialog.test/',wait_until='domcontentloaded')
    page.wait_for_function("AGAPI.cfg && $('#apiProf')._studioDrop && MEM.ready && $('#view-long')._restoring===false")
    page.evaluate("goTo('agent');$('#agApi').open=true")
    page.wait_for_function("AGAPI.models.some(m=>m.id==='cx/gpt-new')")
    expect(page.locator('#agSource [data-source=api]')).to_have_attribute('aria-pressed','true')
    expect(page.locator('#agBig')).to_contain_text('cx/gpt-old')
    assert 'Gemma' not in page.locator('#agBig').inner_text()
    expect(page.locator('#agLocalPanel')).to_be_hidden()
    expect(page.locator('#agApi')).to_be_visible()
    expect(page.locator('#apiKey')).to_have_value('')
    page.locator('#apiModelSelect').locator('..').locator('.studio-dd-btn').click()
    page.locator('#apiModelSelect').locator('..').locator('.studio-dd-option[data-value="cx/gpt-new"]').click()
    page.wait_for_function("AGAPI.cfg.profiles.find(p=>p.id==='am').model==='cx/gpt-new'&&!AGAPI.saving")
    assert any(k=='save' and b=={'id':'am','select_model':'cx/gpt-new'} for k,b in calls),calls
    page.locator('#apiProf').locator('..').locator('.studio-dd-btn').click()
    page.locator('#apiProf').locator('..').locator('.studio-dd-option[data-value=tk]').click()
    page.wait_for_function("AGAPI.cfg.current==='tk'&&AGAPI.models.some(m=>m.id==='tk/claude')&&!AGAPI.saving")
    expect(page.locator('#apiKey')).to_have_value('')
    expect(page.locator('#apiTokenDomain')).to_have_value('https://api.tokenator.top/v1')
    page.locator('#apiModelSelect').locator('..').locator('.studio-dd-btn').click()
    page.locator('#apiModelSelect').locator('..').locator('.studio-dd-option[data-value="tk/claude"]').click()
    page.wait_for_function("AGAPI.cfg.profiles.find(p=>p.id==='tk').model==='tk/claude'&&!AGAPI.saving")
    page.locator('#apiEdit > summary').click()
    page.locator('#apiTokenDomain').locator('..').locator('.studio-dd-btn').click()
    page.locator('#apiTokenDomain').locator('..').locator('.studio-dd-option[data-value="https://api.tokenator.cloud/v1"]').click()
    page.wait_for_function("AGAPI.loaded")
    assert any(k=='models' and b['url']=='https://api.tokenator.cloud/v1' and not b['key'] for k,b in calls),calls
    expect(page.locator('#apiEdit')).to_have_attribute('open','')
    page.locator('#apiSave').click()
    page.wait_for_function("AGAPI.cfg.profiles.find(p=>p.id==='tk').url==='https://api.tokenator.cloud/v1'&&!AGAPI.saving")
    page.locator('#apiNew').click()
    expect(page.locator('#apiProf')).to_have_value('')
    expect(page.locator('#apiKey')).to_have_value('')
    assert len(profiles)==2
    page.locator('#apiName').fill('Second AnyModel account')
    page.locator('#apiKey').fill('fake-test-only')
    page.locator('#apiName').click()  # blur key triggers a catalog GET, not chat
    page.wait_for_function("AGAPI.models.some(m=>m.id==='cx/gpt-new')")
    page.locator('#apiModelSelect').locator('..').locator('.studio-dd-btn').click()
    page.locator('#apiModelSelect').locator('..').locator('.studio-dd-option[data-value="cx/gpt-new"]').click()
    page.locator('#apiSave').click()
    page.wait_for_function("AGAPI.cfg.current==='new'&&!AGAPI.saving")
    assert len(profiles)==3 and {p['id'] for p in profiles}=={'am','tk','new'}
    expect(page.locator('#apiKey')).to_have_value('')
    assert not any('/chat/completions' in p[0] for p in calls)
    page.locator('#agSource [data-source=local]').click()
    page.wait_for_function("!AGAPI.cfg.on&&!AGAPI.saving")
    expect(page.locator('#agLocalPanel')).to_be_visible()
    expect(page.locator('#agApi')).to_be_hidden()
    expect(page.locator('#agBig')).to_contain_text('Gemma 4')
    page.locator('#agLocalSelect').locator('..').locator('.studio-dd-btn').click()
    page.locator('#agLocalSelect').locator('..').locator('.studio-dd-option[data-value=qwen]').click()
    expect(page.locator('#agBig')).to_contain_text('Qwen 3')
    assert not state['on']
    page.locator('#agSource [data-source=api]').click()
    page.wait_for_function("AGAPI.cfg.on&&!AGAPI.saving")
    expect(page.locator('#agBig')).to_contain_text('cx/gpt-new')
    expect(page.locator('#agLocalPanel')).to_be_hidden()
    assert state['local']=='qwen'
    expect(page.locator('#agWh')).to_be_visible()
    page.locator('#agWhTitle').click()
    page.locator('#agSpeechInstall').click()
    expect(page.locator('dialog.workspace-question')).to_contain_text('G:/H3Assistant')
    page.locator('dialog.workspace-question [data-y]').click()
    page.wait_for_function("document.querySelector('#agWh').open")
    assert any(k=='install' and b.get('speech_only') is True for k,b in calls),calls
    # No saved profile is a setup screen, not a fabricated API connection.
    profiles.clear();state['current']='';state['on']=False
    page.evaluate("async()=>{await apiLoad();}")
    page.locator('#agSource [data-source=api]').click()
    expect(page.locator('#agBig')).to_contain_text('API пока не подключён')
    expect(page.locator('#agBig')).to_contain_text('Сейчас выбран локальный режим')
    expect(page.locator('#agApi')).to_be_visible()
    expect(page.locator('#agLocalPanel')).to_be_hidden()
    assert not state['on']
    page.locator('#agSource [data-source=local]').click()
    expect(page.locator('#agBig')).to_contain_text('Qwen 3')
    expect(page.locator('#agApi')).to_be_hidden()
    assert not errors,errors
    browser.close()
print('PASS: API profiles, one-click models, mirrors, new profile, actual source switching, local model selection, independent speech install')
