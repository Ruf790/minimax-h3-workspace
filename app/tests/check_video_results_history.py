"""Video result retention and thumbnail history, with silent synthetic media and mocked job events."""
from pathlib import Path
import io,subprocess
from PIL import Image
from playwright.sync_api import sync_playwright,expect
ui=Path(__file__).parents[1]/'ui'
video=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i','color=c=blue:s=96x160:r=24','-t','0.5','-an','-c:v','libx264','-pix_fmt','yuv420p','-movflags','frag_keyframe+empty_moov','-f','mp4','pipe:1'],capture_output=True,check=True).stdout
b=io.BytesIO();Image.new('RGB',(96,160),'blue').save(b,'JPEG');thumb=b.getvalue()
def row(id,mode,project=None,seed=1):
    result={'id':id,'mode':mode,'url':'/sample-video-'+id+'.mp4','seed':seed,'res':'96×160','len':0.5,'date':'2026-12-24T17:42:00Z','prompt':'test'}
    if project:result['studio_project']={'id':project,'name':project,'workspace':mode}
    return result
initial=[row('old-a','accelerated'),row('old-v','video'),row('own-a','accelerated','projectA'),row('own-v','video','projectA'),{**row('trash-a','accelerated'),'trashed':True},{**row('gone-a','accelerated'),'missing':True}]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1600,'height':1000});page.set_default_timeout(10000)
    errors=[];submitted=[];interrupts=[]
    page.on('pageerror',lambda e:errors.append(e.stack))
    def route(r):
        url=r.request.url
        if '/sample-video-' in url:r.fulfill(body=video,content_type='video/mp4',headers={'Accept-Ranges':'bytes'})
        elif '/api/thumb/' in url:r.fulfill(body=thumb,content_type='image/jpeg')
        elif url.endswith('/ui/accelerated.js'):r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf8'),content_type='text/javascript')
        elif '/api/generate/' in url:
            submitted.append(url);r.fulfill(json={'prompt_id':'test-'+str(len(submitted))})
        elif '/api/accelerated/status?' in url:r.fulfill(json={'local':True,'ready':True,'installing':False,'models':[{'id':'singularity','title':'Singularity'}],'files':[],'nodes':[],'missing_nodes':[],'sol':True})
        elif '/api/interrupt' in url:interrupts.append(r.request.post_data_json);r.fulfill(json={'ok':True})
        elif '/api/library' in url:r.fulfill(json=initial)
        elif '/api/status' in url:r.fulfill(json={'online':True,'engine':'external','models':[],'modes':['accelerated','video'],'setup_done':True,'configured':True})
        elif '/api/llmapi' in url:r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
        elif any(x in url for x in ['/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list']):r.fulfill(json=[])
        elif '/api/reflab/presets' in url:r.fulfill(json={'types':{},'presets':{'character':{},'object':{},'location':{}},'mine':[]})
        elif '/api/' in url:r.fulfill(json={})
        elif '/ui/' in url:r.fulfill(status=404,body='')
        else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf8'),content_type='text/html')
    page.route('**/*',route);page.goto('http://video-history.test/',wait_until='domcontentloaded');page.wait_for_timeout(3500)
    assert not errors,errors
    page.evaluate("goTo('accelerated');$('#view-accelerated')._showStudioEditor()")
    root=page.locator('#view-accelerated');panel=root.locator('#acPreview')
    expect(panel.locator('.result')).to_be_visible()
    expect(panel.locator('.result')).to_have_attribute('src','/sample-video-old-a.mp4')
    expect(panel.locator('.video-history-thumb')).to_have_count(1)
    page.wait_for_function("$('#acPreview .result').readyState>=1")
    root.locator('#acPrompt').fill('Test accelerated');panel.locator('.go').click()
    expect(panel.locator('.stop')).to_be_visible()
    def event(typ,**extra):
        arg={'type':typ,'prompt_id':'test-'+str(len(submitted)),**extra}
        page.evaluate('(m)=>{qHandle(m);promptHandlers.get(m.prompt_id)?.(m)}',arg)
    event('stage',stage='sample',step=1,max=2)
    expect(panel.locator('.pbox')).to_be_visible()
    panel.locator('.video-history-thumb[data-id=old-a]').click()
    expect(page.locator('#viewer')).to_be_visible()
    page.keyboard.press('Escape');expect(panel.locator('.stop')).to_be_visible()
    event('done',item=row('new-a','accelerated',seed=321))
    expect(panel.locator('.result')).to_have_attribute('src','/sample-video-new-a.mp4')
    expect(panel.locator('.result')).to_be_visible()
    expect(panel.locator('.video-history-thumb')).to_have_count(2)
    # The original regression: ordinary prompt/parameter refresh used to call resetFrame.
    root.locator('#acPrompt').fill('Changed future prompt')
    page.wait_for_timeout(1000)
    expect(panel.locator('.result')).to_be_visible()
    expect(panel.locator('.result')).to_have_attribute('src','/sample-video-new-a.mp4')
    expect(panel.locator('.res')).to_be_hidden()
    panel.locator('.video-history-thumb[data-id=old-a]').click()
    expect(panel.locator('.result')).to_have_attribute('src','/sample-video-old-a.mp4')
    expect(panel.locator('.status')).to_contain_text('Seed')
    # Switch projects: unrelated results never bleed into the selected project.
    page.evaluate("setVideoProject($('#view-accelerated'),{id:'projectA',name:'A',folder:'A'});")
    expect(panel.locator('.video-history-thumb')).to_have_count(1)
    expect(panel.locator('.result')).to_have_attribute('src','/sample-video-own-a.mp4')
    page.evaluate("setVideoProject($('#view-accelerated'),null)")
    expect(panel.locator('.video-history-thumb')).to_have_count(2)
    # Ordinary video uses the same player, but independent history.
    page.evaluate("goTo('video');$('#view-video')._showStudioEditor()")
    v=page.locator('#view-video #vPreview')
    expect(v.locator('.video-history-thumb')).to_have_count(1)
    expect(v.locator('.result')).to_have_attribute('src','/sample-video-old-v.mp4')
    page.locator('#vPrompt').fill('Test ordinary video');v.locator('.go').click()
    expect(v.locator('.stop')).to_be_visible()
    event('done',item=row('new-v','video',seed=456))
    expect(v.locator('.result')).to_have_attribute('src','/sample-video-new-v.mp4')
    page.locator('#vPrompt').fill('Next ordinary video')
    page.evaluate('vPrev();vPrev();renderLib()')
    expect(v.locator('.result')).to_be_visible()
    expect(v.locator('.result')).to_have_attribute('src','/sample-video-new-v.mp4')
    expect(v.locator('.video-history-thumb')).to_have_count(2)
    # Re-open the app/profile and show the last result of the relevant workspace.
    initial.insert(0,row('new-a','accelerated',seed=321));initial[0]['date']='2026-12-24T17:43:00Z'
    page.reload(wait_until='domcontentloaded');page.wait_for_timeout(3500)
    page.evaluate("goTo('accelerated');$('#view-accelerated')._showStudioEditor()")
    expect(page.locator('#acPreview .result')).to_be_visible()
    expect(page.locator('#acPreview .result')).to_have_attribute('src','/sample-video-new-a.mp4')
    assert len(submitted)==2,(submitted,errors)
    assert not errors,errors
    browser.close()
print('PASS: real playable synthetic video, retained result after settings changes, thumbnails, generation progress, project isolation, ordinary video and restart')
