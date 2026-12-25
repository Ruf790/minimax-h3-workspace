"""Physical clicks through the actual Accelerated UI; simulated desktop file picker and API, no downloads/GPU."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
ui=Path(__file__).parents[1]/'ui'
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1550,'height':1000})
    page.set_default_timeout(12000)
    page.add_init_script(r"""window.pywebview={api:{pick_model_file:async()=>{window.picked=(window.picked||0)+1;return 'C:/test/minimax-new.safetensors'},pick_folder:async()=> 'D:/Other/models'}}""")
    calls=[]; state={'installing':False,'have':False}
    def route(r):
        u=r.request.url
        if u.endswith('/ui/accelerated.js'):r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='application/javascript')
        elif '/api/accelerated/status?' in u:
            from urllib.parse import parse_qs,urlsplit
            q=parse_qs(urlsplit(u).query)
            calls.append(('status',q))
            r.fulfill(json={'local':True,'ready':False,'installing':state['installing'],'models_folder':'C:/ComfyUI/models','models':[{'id':'singularity','title':'Singularity'},{'id':'fl2va','title':'FL2VA'}],'files':[{'role':'base','title':'Main','category':'diffusion_models','file':'base.safetensors','size':100,'have':True,'selected':'base.safetensors','options':['base.safetensors']},{'role':'text_encoder','title':'Encoder','category':'text_encoders','file':'minimax.safetensors','size':100,'have':state['have'],'options':['minimax-new.safetensors'],'selected':'minimax-new.safetensors' if state['have'] else None}],'nodes':[],'missing_nodes':[]})
        elif '/api/accelerated/file' in u:
            d=r.request.post_data_json;calls.append(('file',d))
            if d['action']=='import':state['have']=True;r.fulfill(json={'ok':True,'pick':'minimax-new.safetensors','message':'Файл добавлен'})
            else:r.fulfill(json={'ok':True})
        elif '/api/accelerated/prepare' in u:
            d=r.request.post_data_json;calls.append(('prepare',d))
            if d.get('preview'):r.fulfill(json={'local':True,'managed':False,'folder':d.get('dir') or 'C:/ComfyUI/models','files':['model.safetensors']})
            else:state['installing']=True;r.fulfill(json={'ok':True})
        elif '/api/status' in u:r.fulfill(json={'online':True,'engine':'external','models':[],'modes':['accelerated'],'setup_done':True,'configured':True})
        elif any(x in u for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list']):r.fulfill(json=[])
        elif '/api/llmapi' in u:r.fulfill(json={'services':{},'profiles':[]})
        elif '/api/reflab/presets' in u:r.fulfill(json={'types':{},'presets':{},'mine':[]})
        elif '/api/' in u:r.fulfill(json={})
        elif '/ui/' in u:r.fulfill(status=404,body='')
        else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
    page.route('**/*',route);page.goto('http://accelerated-actions.test/',wait_until='domcontentloaded');page.wait_for_timeout(2000)
    page.evaluate("goTo('accelerated')");page.locator('#view-accelerated .studio-home-continue').click()
    replace=page.locator('[data-ac-replace=base]');expect(replace).to_be_visible();replace.click()
    sel=page.locator('[data-ac-pick=base]');expect(sel).to_be_visible();sel.select_option('fl2va');expect(page.locator('#acModel')).to_have_value('fl2va')
    page.locator('[data-ac-replace=text_encoder]').click();expect(page.locator('[data-ac-pick=text_encoder]')).to_be_visible()
    page.locator('[data-ac-pick=text_encoder]').select_option('minimax-new.safetensors');page.wait_for_timeout(300)
    assert any(c[0]=='status' and 'minimax-new.safetensors' in str(c[1]) for c in calls)
    page.locator('[data-ac-page=base]').click();expect(page.locator('#acDownload')).to_contain_text('Страница модели открыта')
    page.locator('[data-ac-folder=base]').click();expect(page.locator('#acDownload')).to_contain_text('Папка модели открыта')
    page.locator('[data-ac-download=text_encoder]').click();expect(page.get_by_text('Куда сохранить модели?')).to_be_visible();page.locator('.modal [data-change]').click();expect(page.get_by_text('D:/Other/models',exact=True)).to_be_visible();page.locator('.modal [data-y]').click();expect(page.locator('#acDownload')).to_contain_text('D:/Other/models')
    assert any(c[0]=='prepare' and c[1].get('confirmed_folder')=='D:/Other/models' for c in calls)
    # Even if the final WebSocket event is lost: page and folder remain usable, status unlocks writes.
    page.locator('[data-ac-page=base]').click();expect(page.locator('#acDownload')).to_contain_text('Страница модели открыта')
    page.locator('[data-ac-replace=base]').click();expect(sel).to_be_hidden()
    state['installing']=False;page.locator('#acCheck').click();page.wait_for_timeout(300)
    page.locator('[data-ac-import=text_encoder]').click();expect(page.locator('#acDownload')).to_contain_text('Файл добавлен')
    expect(page.locator('.ac-file[data-role=text_encoder]')).to_contain_text('Установлено')
    assert page.evaluate('window.picked')==1
    assert any(c[0]=='file' and c[1]['action']=='import' and c[1]['path']=='C:/test/minimax-new.safetensors' for c in calls)
    browser.close()
print('PASS: replacement, compatible options, model page, folder, explicit download destination, missed-event recovery, import and status refresh')
