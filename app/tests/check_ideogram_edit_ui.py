"""Ideogram Edit UI mocked queue; no model downloads or actual API calls."""
from pathlib import Path
import io,json,base64
from PIL import Image
from playwright.sync_api import sync_playwright,expect
ui=Path(__file__).parents[1]/"ui"
def styled_select(sel,value):
    wrap=sel.locator('..')
    wrap.locator('.studio-dd-btn').click()
    expect(wrap.locator('.studio-dd-menu')).to_be_visible()
    wrap.locator('[data-value="'+value+'"]').click()
    expect(sel).to_have_value(value)
    expect(wrap.locator('.studio-dd-menu')).to_be_hidden()

def pic(color):
    stream=io.BytesIO();Image.new("RGB",(512,768),color).save(stream,"PNG");return stream.getvalue()
source=pic("blue");reference=pic("orange");mask=pic("white")
sample={"instruction_caption":{"high_level_instruction":"Edit image 1","content_change_instructions":[{"type":"background_variation","desc":"orange background"}],"content_that_stay_the_same":[],"style_change_instructions":[],"style_that_stay_the_same":[]}}
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={"width":1600,"height":900})
    page.set_default_timeout(10000)
    calls=[];errors=[];page.on("pageerror",lambda e:(errors.append(e.stack),print(e.stack)))
    def route(r):
        url=r.request.url
        if url.endswith('/ui/accelerated.js'):r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
        elif '/api/ideogram/status' in url:r.fulfill(json={"online":True,"samplers":["euler","heun"],"model_folder":r"G:\\ModelHub\\models","files":[{"role":"ideogram_unet","category":"diffusion_models","file":"ideogram.safetensors","have":True}]})
        elif '/api/ideogram/magic' in url:
            calls.append(("magic",r.request.post_data_buffer));r.fulfill(json={"caption":json.dumps(sample)})
        elif '/api/agent/chat' in url:
            body=r.request.post_data_json
            assert body['target']=='ideograme' and body['ctx']['images']==2
            imgs=body['messages'][0]['images'];assert len(imgs)==2
            for i,data in enumerate(imgs):
                assert data.startswith('data:image/jpeg;base64,'),data[:50]
                img=Image.open(io.BytesIO(base64.b64decode(data.split(',',1)[1],validate=True)))
                assert img.size==(512,768),img.size
                rgb=img.convert('RGB').getpixel((256,384));assert (rgb[2]>220 if i==0 else rgb[0]>220 and rgb[2]<30),rgb
            calls.append(("agent",body))
            r.fulfill(body='data: '+json.dumps({'type':'delta','text':json.dumps(sample)})+'\n\ndata: {"type":"done"}\n\n',content_type='text/event-stream')
        elif '/api/ideogram/caption' in url:
            assert r.request.post_data_json["edit"];r.fulfill(json={"caption":json.dumps(sample)})
        elif '/api/generate/qwen' in url:
            calls.append(("generate",r.request.post_data_buffer));r.fulfill(json={"prompt_id":"ideo-edit-test"})
        elif '/api/status' in url:r.fulfill(json={"online":True,"engine":"external","models":[],"modes":["qwen","ideogram"],"setup_done":True,"configured":True})
        elif '/api/' in url:
            if any(x in url for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list']):r.fulfill(json=[])
            elif '/api/llmapi' in url:r.fulfill(json={"services":{"openrouter":{"title":"Test","keyurl":"","model":""}},"profiles":[]})
            elif '/api/reflab/presets' in url:r.fulfill(json={"types":{},"presets":{"character":{},"object":{},"location":{}},"mine":[]})
            else:r.fulfill(json={})
        elif '/ui/' in url:r.fulfill(status=404,body='')
        else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
    page.route("**/*",route);page.goto("http://ideogram-edit.test",wait_until="domcontentloaded");page.wait_for_timeout(3500);page.evaluate("goTo('qwen')")
    q=page.locator("#view-qwen")
    # Open the studio's actual editing page if project shell is present.
    page.evaluate("()=>{const v=document.querySelector('#view-qwen');if(v._showStudioEditor)v._showStudioEditor();}")
    q.locator(".qw-select summary").click()
    expect(q.locator(".qw-eng button[data-e=ideogram]")).to_be_visible()
    q.locator(".qw-eng button[data-e=ideogram]").click()
    expect(q.locator(".qw-model-badge")).to_have_text("Готова")
    expect(q.locator(".qw-ideo-panel")).to_be_visible()
    expect(q.locator(".qw-selected-name")).to_have_css("font-size","17px")
    expect(q.locator(".qw-ideobtn")).to_have_css("font-size","15.5px")
    expect(q.locator(".qw-ideo-gencard")).to_be_visible()
    expect(q.locator(".qw-ideo-snapcard")).to_be_visible()
    expect(q.locator(".qw-license-note")).to_be_hidden()
    expect(q.locator(".qw-ideo-prompt .qw-ideo-mode").locator("..").locator(".studio-dd-btn")).to_be_visible()
    q.locator("#qwDrop input").set_input_files({"name":"source.png","mimeType":"image/png","buffer":source})
    q.locator("#qwDrop2 input").set_input_files({"name":"ref.png","mimeType":"image/png","buffer":reference})
    expect(q.locator(".qw-ideo-dim")).to_contain_text("512×768")
    q.locator(".qw-prompt").fill("Change the background to orange as image 2")
    q.locator(".qw-ideo-prepare").click()
    expect(q.locator(".qw-ideo-status")).to_contain_text("JSON готов")
    expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    expect(q.locator(".qw-ideo-json")).not_to_have_attribute("open","")
    q.locator(".qw-ideo-json summary").click()
    expect(q.locator(".qw-ideo-caption")).to_be_visible()
    clear=q.locator(".qw-ideo-caption").locator("..").locator(".ta-x")
    expect(clear).to_be_visible()
    clear.click()
    expect(q.locator(".qw-ideo-caption")).to_have_value("")
    expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Не создан")
    q.locator(".qw-ideo-json summary").click()
    styled_select(q.locator(".qw-ideo-mode"),"agent")
    q.locator(".qw-ideo-prepare").click()
    page.locator(".modal").filter(has_text="Передать изображения").get_by_role("button",name="Сформировать",exact=True).click()
    expect(q.locator(".qw-ideo-status")).to_contain_text("JSON готов")
    expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    assert b'name="image2"' in calls[0][1]
    # An existing saved draft from the previous build used [prompt,dims,smallRefs,files,cards,photos].
    # Legacy keys must remain reusable without requiring another paid request.
    page.evaluate("""()=>{const saved=IMG.qwen.snapshot(), st=saved.drafts.edit.S, k=JSON.parse(st.ideoKey);st.ideoKey=JSON.stringify([k[0],[512,768],false,k[1],k[2],k[3]]);IMG.qwen.restore(saved);}""")
    expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    # Changing output resolution must not invalidate or re-request an existing Agent JSON.
    styled_select(q.locator(".qw-ideo-mp"),"4")
    expect(q.locator(".qw-ideo-dim")).to_contain_text("1664×2496")
    expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    assert [x[0] for x in calls]==["magic","agent"]
    assert q.locator(".qw-ideo-snap-tune").evaluate("el=>el.nextElementSibling.classList.contains('qw-ideo-maskgroup')")
    q.locator('[data-ideo="ideoMask"]').check()
    q.locator(".qw-ideo-draw").click()
    painter=page.locator(".modal").filter(has_text="Маска Snapback")
    expect(painter.locator("canvas")).to_be_visible()
    painter.locator("canvas").click(position={"x":70,"y":80})
    painter.get_by_role("button",name="Применить маску").click()
    expect(q.locator(".qw-ideo-maskstate")).to_have_text("Маска готова")
    q.locator(".qw-ideo-maskfile").set_input_files({"name":"mask.png","mimeType":"image/png","buffer":mask})
    expect(q.locator(".qw-ideo-maskstate")).to_have_text("Маска готова")
    expect(q.locator(".qw-seed [data-sf=\"1\"]")).to_be_visible()
    q.locator(".qw-seed [data-sf=\"1\"]").click()
    expect(q.locator(".qw-seed [data-seedin]")).to_have_value("42")
    styled_select(q.locator(".qw-ideo-sampler"),'heun')
    q.locator('[data-ideo="ideoSteps"]').fill("18");q.locator('[data-ideo="ideoSteps"]').press("Tab")
    q.locator(".ip-go").click()
    page.wait_for_function("promptHandlers.has('ideo-edit-test')")
    assert [x[0] for x in calls]==["magic","agent","generate"],[x[0] for x in calls]
    payload=calls[2][1]
    for x in [b'name="engine"\r\n\r\nideogram',b'name="image2"',b'name="mask"',b'name="ideo_caption"',b'name="ideo_sampler"\r\n\r\nheun',b'name="ideo_steps"\r\n\r\n18',b'name="width"\r\n\r\n1664',b'name="height"\r\n\r\n2496']:assert x in payload,x
    result_url='data:image/png;base64,'+base64.b64encode(reference).decode()
    page.evaluate("""url=>{let it={id:'edit-result',url,mode:'qwen',kind:'image',date:new Date(),seed:7};LIB.push(it);promptHandlers.get('ideo-edit-test')({type:'done',prompt_id:'ideo-edit-test',item:it});}""",result_url)
    frame=q.locator('.ip-frame')
    page.wait_for_timeout(100)
    assert frame.bounding_box()['height']<=page.viewport_size['height']*.40
    q.locator('.ip-size-slider').fill('20')
    expect(q.locator('.ip-size-value')).to_have_text('20%')
    q.locator('.ip-size-reset').click()
    q.get_by_role("button",name="До / После").click()
    expect(page.locator(".ic-range")).to_be_visible()
    page.locator(".ic-range").fill("80")
    assert "20%" in page.locator(".ic-before").evaluate("el=>el.style.clipPath")
    page.get_by_role("button",name="Закрыть",exact=True).last.click()
    assert not errors,errors
    import os
    if os.environ.get("IDEO_UI_SCREENSHOT"):
        q.locator(".qw-ideo-panel").screenshot(path=os.environ["IDEO_UI_SCREENSHOT"])
    browser.close()
print("PASS: Ideogram edit model, source/reference order, JSON, mask, sampler, and before/after slider.")
