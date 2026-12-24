"""Story and character sheet integration through actual UI; all web APIs mocked."""
from pathlib import Path
import io,json
from PIL import Image
from playwright.sync_api import sync_playwright,expect
ui=Path(__file__).parents[1]/"ui"
t2i={"high_level_description":"Scene","compositional_deconstruction":{"background":"Sea","elements":[{"type":"obj","desc":"A person"}]}}
i2i={"instruction_caption":{"high_level_instruction":"Make character sheet","content_change_instructions":[],"content_that_stay_the_same":[],"style_change_instructions":[],"style_that_stay_the_same":[]}}
buf=io.BytesIO();Image.new("RGB",(256,384),"blue").save(buf,"PNG")
def select(q,selector,value):
    wrap=q.locator(selector).locator("..")
    wrap.locator(".studio-dd-btn").click()
    wrap.locator('[data-value="'+value+'"]').click()
    expect(q.locator(selector)).to_have_value(value)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={"width":1600,"height":900});page.set_default_timeout(8000)
    errors=[];calls=[];page.on("pageerror",lambda e:errors.append(str(e)))
    def route(r):
        url=r.request.url
        if url.endswith("/ui/accelerated.js"):r.fulfill(body=(ui/"accelerated.js").read_text(encoding="utf-8"),content_type="text/javascript")
        elif "/api/ideogram/status" in url:r.fulfill(json={"online":True,"samplers":["euler","heun"],"files":[]})
        elif "/api/ideogram/magic" in url:
            calls.append(("magic",r.request.post_data_buffer));r.fulfill(json={"caption":json.dumps(i2i)})
        elif "/api/agent/chat" in url:
            data=r.request.post_data_json;calls.append(("agent",data))
            assert data["target"]=="ideogramt" and data["ctx"]["frame_count"]==2 and data["ctx"]["composition"]=="story",data
            r.fulfill(body="data: "+json.dumps({"type":"delta","text":json.dumps([t2i,t2i])})+"\n\ndata: "+json.dumps({"type":"done"})+"\n\n",content_type="text/event-stream")
        elif "/api/ideogram/caption" in url:
            data=r.request.post_data_json;r.fulfill(json={"caption":data["caption"]})
        elif "/api/generate/qwen" in url:
            calls.append(("generate",r.request.post_data_buffer));r.fulfill(json={"prompt_id":"job"+str(len(calls))})
        elif "/api/" in url:
            if any(x in url for x in ["/api/library","/api/refmodes","/api/results/projects","/api/reflab/runs","/api/long/project?list"]):r.fulfill(json=[])
            elif "/api/status" in url:r.fulfill(json={"online":True,"engine":"external","models":[],"modes":["qwen","ideogram"],"setup_done":True,"configured":True})
            elif "/api/llmapi" in url:r.fulfill(json={"services":{"openrouter":{"title":"Test","keyurl":"","model":""}},"profiles":[]})
            elif "/api/reflab/presets" in url:r.fulfill(json={"types":{},"presets":{"character":{},"object":{},"location":{}},"mine":[]})
            else:r.fulfill(json={})
        elif "/ui/" in url:r.fulfill(status=404,body="")
        else:r.fulfill(body=(ui/"index.html").read_text(encoding="utf-8"),content_type="text/html")
    page.route("**/*",route);page.goto("http://ideogram-composition.test/",wait_until="domcontentloaded");page.wait_for_timeout(3500)
    page.evaluate("openImgEdit('story')")
    q=page.locator("#view-qwen")
    q.locator(".qw-select summary").click();expect(q.locator(".qw-ideobtn")).to_be_visible();q.locator(".qw-ideobtn").click()
    expect(q.locator(".qw-choose-open")).to_contain_text("5 моделей")
    expect(q.locator(".qw-ideo-prompt")).to_be_visible();expect(q.locator(".qw-ideo-snapcard")).to_be_hidden()
    expect(q.locator(".qw-ideo-dim")).to_contain_text("на кадр")
    # Whole storyboard by text, with no source or Snapback.
    q.locator('.qw-fr [data-fr="0"]').click();q.locator(".qw-prompt").fill("Two panels: hero meets friend, they walk")
    q.locator('.qw-story-asp [data-qa="1:1"]').click()
    expect(q.locator(".qw-story-asplabel")).to_have_text("Формат всего листа")
    expect(q.locator(".qw-story-aspsize")).to_have_text("1024×1024 px")
    select(q,".qw-ideo-mode","text");q.locator(".ip-go").click()
    page.wait_for_function("promptHandlers.has('job1')")
    payload=calls[0][1]
    assert b'name="kind"\r\n\r\nstory' in payload and b'name="frames"\r\n\r\n0' in payload and b'name="image"' not in payload and b'name="ideo_snapback"\r\n\r\n0' in payload,payload
    assert b'name="aspect"\r\n\r\n1:1' in payload and b'name="width"\r\n\r\n1024' in payload,payload
    page.evaluate("(()=>{const ev={type:'error',prompt_id:'job1',message:'mock complete'};qHandle(ev);promptHandlers.get('job1')(ev);})()")
    # Frame-by-frame agent preparation, reuse JSON when MP changes.
    q.locator('.qw-fr [data-fr="1"]').click();q.locator(".qw-prompt").fill("1: Person on the beach\n2: Person enters a boat")
    q.locator('.qw-story-asp [data-qa="9:16"]').click()
    expect(q.locator(".qw-story-asplabel")).to_have_text("Формат каждого кадра")
    expect(q.locator(".qw-story-aspsize")).to_have_text("768×1376 px")
    select(q,".qw-ideo-mode","agent");q.locator(".qw-ideo-prepare").click()
    page.locator(".modal").filter(has_text="Сформировать JSON выбранной LLM").get_by_role("button",name="Сформировать",exact=True).click()
    expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    select(q,".qw-ideo-mp","8");expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    q.locator('.qw-story-asp [data-qa="1:1"]').click()
    expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    q.locator('.qw-story-asp [data-qa="9:16"]').click()
    expect(q.locator(".qw-story-aspsize")).to_have_text("2176×3872 px")
    expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    q.locator(".ip-go").click();page.wait_for_function("promptHandlers.has('job3')")
    payload=calls[-1][1];assert b'name="frames"\r\n\r\n1' in payload and b'name="ideo_caption"' in payload and b'name="width"\r\n\r\n2176' in payload,payload
    assert [x[0] for x in calls]==["generate","agent","generate"],calls
    page.evaluate("(()=>{const ev={type:'error',prompt_id:'job3',message:'mock complete'};qHandle(ev);promptHandlers.get('job3')(ev);})()")
    for engine in ("qwen","flux","moss","h3img"):
        q.locator(".qw-select summary").click();q.locator(".qw-eng [data-e="+engine+"]").click()
        q.locator('.qw-story-asp [data-qa="9:16"]').click()
        dims=q.locator(".qw-story-aspsize").inner_text().split()[0].split("×")
        assert int(dims[0])<int(dims[1]),(engine,dims)
        q.locator('.qw-story-asp [data-qa="1:1"]').click()
        dims=q.locator(".qw-story-aspsize").inner_text().split()[0].split("×")
        assert dims[0]==dims[1],(engine,dims)
    q.locator(".qw-select summary").click();q.locator(".qw-ideobtn").click()
    q.locator('.qw-story-asp [data-qa="9:16"]').click()
    # Character sheet is a separate draft, receives a portrait and landscape output.
    page.evaluate("openImgEdit('sheet')")
    q.locator(".qw-select summary").click();q.locator(".qw-ideobtn").click()
    expect(q.locator(".qw-ideo-prompt")).to_be_visible();expect(q.locator(".qw-ideo-snapcard")).to_be_hidden()
    q.locator("#qwDrop input").set_input_files({"name":"synthetic.png","mimeType":"image/png","buffer":buf.getvalue()})
    q.locator('.qw-pn [data-p="6"]').click()
    expect(q.locator(".qw-ideo-dim")).to_contain_text("на весь лист")
    select(q,".qw-ideo-mode","magic");q.locator(".qw-ideo-prepare").click();expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    select(q,".qw-ideo-mp","8");expect(q.locator(".qw-ideo-jsonbadge")).to_have_text("Готово")
    q.locator(".ip-go").click();page.wait_for_function("promptHandlers.has('job5')")
    payload=calls[-1][1];assert b'name="kind"\r\n\r\nsheet' in payload and b'name="panels"\r\n\r\n6' in payload and b'name="image"' in payload and b'name="ideo_caption"' in payload,payload
    assert b'name="mask"' not in payload
    assert [x[0] for x in calls]==["generate","agent","generate","magic","generate"],calls
    assert not errors,errors
    browser.close()
print("PASS: Ideogram storyboard whole sheet, separate frames, agent JSON reuse, character sheet with portrait reference, Magic JSON reuse.")
