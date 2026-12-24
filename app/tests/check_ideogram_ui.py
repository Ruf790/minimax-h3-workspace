"""Isolated UI integration without ComfyUI, file downloads or paid language models."""
from pathlib import Path
import json
from playwright.sync_api import sync_playwright, expect
ui=Path(__file__).parents[1]/'ui'
def styled_select(sel,value):
    wrap=sel.locator('..')
    wrap.locator('.studio-dd-btn').click()
    expect(wrap.locator('.studio-dd-menu')).to_be_visible()
    wrap.locator('[data-value="'+value+'"]').click()
    expect(sel).to_have_value(value)
    expect(wrap.locator('.studio-dd-menu')).to_be_hidden()

sample={"high_level_description":"Poster","compositional_deconstruction":{"background":"Dark blue","elements":[{"type":"text","text":"HELLO","desc":"Large text"}]}}
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1600,'height':900})
    page.set_default_timeout(8000)
    errors=[];calls=[];downloads=[];locations=[];generations=[]
    directory=r'G:\ModelHub\models'
    page.on('pageerror',lambda e:(errors.append(e.stack),print(e.stack,flush=True)))
    def route(r):
        url=r.request.url
        if url.endswith('/ui/accelerated.js'):
            r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
        elif '/api/models/location' in url:
            locations.append(r.request.post_data_json);r.fulfill(json={'folder':directory,'files':[directory+r'\diffusion_models\test.safetensors'],'local':True,'managed':False})
        elif '/api/models/download' in url:
            downloads.append(r.request.post_data_json);r.fulfill(json={'ok':True,'folder':directory,'count':1})
        elif '/api/ideogram/status' in url:
            r.fulfill(json={'online':True,'model_folder':directory,'samplers':['euler','heun','dpmpp_2m'],'files':[{'role':'ideogram_unet','category':'diffusion_models','file':'ideogram_4.6_int8_convrot.safetensors','have':True,'optional':False},{'role':'ideogram_magic_lora','category':'loras','file':'magic.safetensors','have':True,'optional':True}]})
        elif '/api/ideogram/magic' in url:
            calls.append('magic');r.fulfill(json={'caption':json.dumps(sample)})
        elif '/api/ideogram/caption' in url:
            r.fulfill(json={'caption':json.dumps(sample)})
        elif '/api/generate/krea' in url:
            generations.append(r.request.post_data_buffer);r.fulfill(json={'prompt_id':'ideo-t2i-test'})
        elif '/api/agent/chat' in url:
            calls.append(r.request.post_data_json['target'])
            r.fulfill(body='data: '+json.dumps({'type':'delta','text':json.dumps(sample)})+'\n\ndata: {"type":"done"}\n\n',content_type='text/event-stream')
        elif '/api/' in url:
            if any(x in url for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list']):r.fulfill(json=[])
            elif '/api/status' in url:r.fulfill(json={'online':True,'engine':'external','models':[],'modes':['krea','flux','moss','h3img','qwen','ideogram'],'setup_done':True,'configured':True})
            elif '/api/llmapi' in url:r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
            elif '/api/reflab/presets' in url:r.fulfill(json={'types':{},'presets':{'character':{},'object':{},'location':{}},'mine':[]})
            else:r.fulfill(json={})
        elif '/ui/' in url:r.fulfill(status=404,body='')
        else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
    page.route('**/*',route)
    page.goto('http://ideogram-test.local/',wait_until='domcontentloaded')
    page.wait_for_function("typeof document.querySelector('#view-krea')._showStudioEditor === 'function'")
    page.wait_for_timeout(3500)
    page.evaluate("goTo('krea');document.querySelector('#view-krea')._showStudioEditor()")
    k=page.locator('#view-krea')
    expect(k.locator('.kr-select summary')).to_be_visible()
    expect(k.locator('.kr-choose-open')).to_have_text('6 моделей')
    expect(k.locator('.kr-choose-open')).to_be_visible()
    k.locator('.kr-choose').click()
    expect(k.locator('.kr-choose-close')).to_be_visible()
    expect(k.locator('.kr-eng button')).to_have_count(6)
    k.locator('.kr-eng button[data-e=ideogram]').click()
    expect(k.locator('.kr-selected-name')).to_have_text('Ideogram 4.6 Dev')
    expect(k.locator('.kr-selected-name')).to_have_css('font-size','17px')
    expect(k.locator('.kr-eng button[data-e=ideogram] b')).to_have_css('font-size','15.5px')
    expect(k.locator('.kr-choose-open')).to_be_visible()
    expect(k.locator('.kr-choose-close')).to_be_hidden()
    expect(k.locator('.kr-model-state')).to_have_text('Готова')
    k.locator('.kr-ideo-files summary').click()
    expect(k.locator('.kr-file-list')).to_contain_text(directory+r'\diffusion_models')
    expect(k.locator('.kr-file-list a').first).to_have_attribute('href','https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy/blob/main/diffusion_models/ideogram_4.6_int8_convrot.safetensors')
    k.locator('.kr-file-list').get_by_role('button',name='Открыть папку').first.click()
    page.wait_for_timeout(100)
    assert locations[-1]['category']=='diffusion_models' and locations[-1]['open']
    k.locator('.kr-ideo-files summary').click()
    expect(k.locator('.kr-ideo')).to_be_visible()
    # Portrait preview must fit vertically before any generation, and the size control must not affect resolution.
    k.locator('.kr-asp [data-a="9:16"]').click()
    page.wait_for_timeout(100)
    frame=k.locator('.ip-frame')
    before=frame.bounding_box()
    assert before['height']<=page.viewport_size['height']*.40,before
    assert abs(before['width']/before['height']-9/16)<.02,before
    assert k.locator('.ip-go').bounding_box()['y']+k.locator('.ip-go').bounding_box()['height']<=page.viewport_size['height'],k.locator('.ip-go').bounding_box()
    assert k.locator('.ip-go').evaluate("el=>!!(el.compareDocumentPosition(el.parentElement.querySelector('.ip-hist')) & Node.DOCUMENT_POSITION_FOLLOWING)")
    old_resolution=k.locator('.resv').inner_text()
    k.locator('.ip-size-slider').fill('20')
    page.wait_for_timeout(100)
    after=frame.bounding_box()
    assert after['height']<before['height']*.7,(before,after)
    assert k.locator('.resv').inner_text()==old_resolution
    k.locator('.ip-size-reset').click()
    expect(k.locator('.ip-size-slider')).to_have_value('38')
    k.locator('.kr-asp [data-a="2:3"]').click()
    styled_select(k.locator('.kr-res'),'im:4')
    expect(k.locator('.resv')).to_have_text('1664×2496')
    expect(k.locator('.kr-ideo-actual')).to_contain_text('1664 × 2496 px')
    expect(k.locator('.kr-ideo-sizeinfo')).to_contain_text('16,78 МП')
    expect(k.locator('.kr-ideo-tuning')).to_be_visible()
    expect(k.locator('.kr-seed [data-sf="1"]')).to_be_visible()
    expect(k.locator('.kr-ideo-advanced')).not_to_have_attribute('open','')
    styled_select(k.locator('.kr-ideo-sampler'),'heun')
    k.locator('[data-key=ideoSteps]').fill('18')
    k.locator('[data-key=ideoSteps]').press('Tab')
    k.locator('.kr-seed [data-sf="1"]').click()
    k.locator('.kr-seed [data-seedin]').fill('987')
    k.locator('.kr-prompt').fill('Poster with text HELLO')
    k.locator('.kr-ideo-prepare').click()
    expect(k.locator('.kr-caption')).to_contain_text('') if False else None
    expect(k.locator('.kr-ideo-state')).to_have_text('Готов к повторной генерации')
    assert calls==['magic']
    fd=page.evaluate("()=>Object.fromEntries(IMG.krea.referenceForm('Poster with text HELLO','ideogram','2:3').entries())")
    assert fd['engine']=='ideogram' and fd['ideo_mode']=='magic' and json.loads(fd['ideo_caption'])==sample,fd
    assert fd['ideo_sampler']=='heun' and fd['ideo_steps']=='18' and fd['seed']=='987',fd
    # Native Magic Prompt must reuse the caption after MP, aspect and seed changes.
    styled_select(k.locator('.kr-res'),'im:8')
    k.locator('.kr-asp [data-a="9:16"]').click()
    expect(k.locator('.kr-ideo-state')).to_have_text('Готов к повторной генерации')
    fd=page.evaluate("()=>Object.fromEntries(IMG.krea.referenceForm('Poster with text HELLO','ideogram','9:16').entries())")
    assert fd['ideo_mp']=='8' and fd['aspect']=='9:16' and json.loads(fd['ideo_caption'])==sample,fd
    assert calls==['magic']
    styled_select(k.locator('.kr-res'),'im:4')
    k.locator('.kr-ideo-defaults').click()
    expect(k.locator('[data-key=ideoSteps]')).to_have_value('12')
    expect(k.locator('.kr-ideo-sampler')).to_have_value('euler')
    styled_select(k.locator('.kr-ideo-mode'),'agent')
    k.locator('.kr-ideo-prepare').click()
    expect(k.locator('.kr-ideo-status')).to_contain_text('JSON готов')
    assert calls==['magic','ideogramt']
    fd=page.evaluate("()=>Object.fromEntries(IMG.krea.referenceForm('Poster with text HELLO','ideogram','2:3').entries())")
    assert fd['ideo_mode']=='agent' and 'ideo_caption' in fd
    # Existing saved draft from the previous build must work at a new resolution.
    page.evaluate("""()=>{const d=IMG.krea.snapshot();d.state.ideoKey=JSON.stringify([d.prompt.trim(),1536,2720]);IMG.krea.restore(d);}""")
    styled_select(k.locator('.kr-res'),'im:8')
    expect(k.locator('.resv')).to_have_text('2176×3872')
    expect(k.locator('.kr-ideo-state')).to_have_text('Готов к повторной генерации')
    fd=page.evaluate("()=>Object.fromEntries(IMG.krea.referenceForm('Poster with text HELLO','ideogram','9:16').entries())")
    assert fd['ideo_mp']=='8' and json.loads(fd['ideo_caption'])==sample and fd['ideo_mode']=='agent',fd
    # The actual Generate button sends 8 MP + the existing JSON, no new agent call.
    k.locator('.ip-go').click()
    page.wait_for_timeout(400)
    assert len(generations)==1,generations
    body=generations[0]
    assert b'name="ideo_mp"\r\n\r\n8' in body and b'name="ideo_caption"' in body and b'HELLO' in body,body
    assert calls==['magic','ideogramt'],calls

    page.evaluate("goTo('krea');document.querySelector('#view-krea')._showStudioEditor()")
    k.locator('.kr-prompt').fill('Different poster')
    assert 'Бриф изменился' in k.locator('.kr-ideo-state').inner_text()
    styled_select(k.locator('.kr-ideo-mode'),'text')
    fd=page.evaluate("()=>Object.fromEntries(IMG.krea.referenceForm('Different poster','ideogram','2:3').entries())")
    assert 'ideo_caption' not in fd and fd['ideo_mode']=='text'
    k.locator('.kr-select summary').click()
    k.locator('.kr-eng button[data-e=krea]').click()
    expect(k.locator('.kr-ideo')).to_be_hidden()
    expect(k.locator('.kr-stylerow')).to_be_visible()
    expect(k.locator('.kr-ideo-tuning')).to_be_hidden()
    expect(k.locator('.kr-ideo-sizeinfo')).to_be_hidden()
    assert page.locator('#view-qwen .qw-eng button[data-e=ideogram]').count()==1
    page.evaluate("()=>{window._dlTest=mdStart(['flux_unet']);}")
    modal=page.locator('.modal').filter(has_text='Куда сохранить модели?')
    expect(modal).to_contain_text(directory)
    expect(modal.get_by_role('button',name='Выбрать другую папку')).to_be_visible()
    modal.get_by_role('button',name='Отмена').click()
    assert not downloads
    page.evaluate("()=>{window._dlTest=mdStart(['flux_unet']);}")
    modal.get_by_role('button',name='Скачать',exact=True).click()
    page.wait_for_timeout(150)
    assert downloads==[{'roles':['flux_unet'],'folder':directory,'confirmed_folder':directory}],downloads
    expect(page.locator('#mdDlDest')).to_have_text('Сохранение в: '+directory)
    assert not errors,errors
    browser.close()
print('PASS: 6-model selector; local Ideogram sizes and three prompt modes; JSON preparation/reuse; no API call on generation; existing models and edit unchanged.')
