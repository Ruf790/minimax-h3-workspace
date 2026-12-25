"""Regression of shared local model blocks: real clicks, fake API, no downloads."""
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ui=Path(__file__).parents[1]/'ui'
with sync_playwright() as p:
 b=p.chromium.launch(headless=True);page=b.new_page(viewport={'width':1600,'height':1000});page.set_default_timeout(10000)
 page.add_init_script("window.pywebview={api:{pick_folder:async()=> 'D:/Other/models'}}")
 calls=[]; errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 model={'role':'qwen_unet','title':'Qwen','file':'qwen.safetensors','name':'Workspace/qwen.safetensors','category':'diffusion_models','folder':'diffusion_models','size':100,'have':False,'checked':True,'target':'C:/ComfyUI/models/diffusion_models/Workspace/qwen.safetensors','url':'https://huggingface.co/test/resolve/main/qwen.safetensors','page':'https://huggingface.co/test/blob/main/qwen.safetensors','modes':['qwen']}
 def route(r):
  u=r.request.url
  if u.endswith('/ui/accelerated.js'):r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
  elif '/api/models/location' in u:
   d=r.request.post_data_json;calls.append(('loc',d));folder=d.get('folder') or 'C:/ComfyUI/models';r.fulfill(json={'local':True,'folder':folder,'files':[model] if d.get('mode') else [folder+'/diffusion_models/Workspace/qwen.safetensors'],'managed':False,'ok':True})
  elif '/api/models/download' in u:calls.append(('dl',r.request.post_data_json));r.fulfill(json={'ok':True,'folder':'D:/Other/models'})
  elif '/api/prepare_location' in u:
   d=r.request.post_data_json;calls.append(('prep-loc',d));r.fulfill(json={'models':d.get('dir') or 'C:/ComfyUI/models','nodes':'C:/ComfyUI/custom_nodes'})
  elif '/api/prepare_item' in u:calls.append(('item',r.request.post_data_json));r.fulfill(json={'ok':True})
  elif '/api/models/compat?' in u:r.fulfill(json={'name':'qwen.safetensors','notes':[],'custom':[],'loras':[]})
  elif '/api/status' in u:r.fulfill(json={'online':True,'engine':'external','models':[model],'modes':['qwen'],'setup_done':True,'configured':True})
  elif any(x in u for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list']):r.fulfill(json=[])
  elif '/api/llmapi' in u:r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
  elif '/api/reflab/presets' in u:r.fulfill(json={'types':{},'presets':{},'mine':[]})
  elif '/api/' in u:r.fulfill(json={})
  elif '/ui/' in u:r.fulfill(status=404,body='')
  else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
 page.route('**/*',route);page.goto('http://models-test.local',wait_until='domcontentloaded');page.wait_for_timeout(2000);page.evaluate("goTo('qwen')")
 box=page.locator('#view-qwen .mdl-pick');expect(box).to_have_count(1)
 if box.get_attribute('data-open')!='1':box.locator('.mp-head').click()
 detail=box.locator('details').filter(has=page.locator('.mp-files')).first
 detail.locator('summary').click();expect(box.locator('.mp-files')).to_contain_text('C:/ComfyUI/models/diffusion_models/Workspace/qwen.safetensors');expect(box.locator('.mp-files a')).to_have_attribute('href',model['page'])
 box.locator('.mp-ffolder').click();page.wait_for_timeout(100);assert ('loc',{'role':'qwen_unet','open':True}) in calls
 box.locator('.mp-fdl').click();expect(page.get_by_text('Куда сохранить модели?')).to_be_visible();page.locator('.modal [data-n]').click();assert not any(t=='dl' for t,d in calls)
 box.locator('.mp-fdl').click();page.locator('.modal [data-change]').click();expect(page.get_by_text('D:/Other/models',exact=True)).to_be_visible();page.locator('.modal [data-y]').click();page.wait_for_timeout(200);assert ('dl',{'roles':['qwen_unet'],'folder':'D:/Other/models','confirmed_folder':'D:/Other/models'}) in calls
 # Exercise the very same component used by TripoSplat/Trellis, animation/stickers and UltraTex.
 page.evaluate("""()=>{const e=document.createElement('div');e.id='needs-test';e.style='position:fixed;top:50px;left:50px;width:650px;background:#222;z-index:9000;padding:20px';document.body.append(e);const n=needs.make({page:'td',box:e,url:'/api/td/prepare',body:()=>({variant:'triposplat'}),reload:async()=>{}});n.show({managed:false,modelsDir:'C:/ComfyUI/models',nodesDir:'C:/ComfyUI/custom_nodes',auto:true,rows:[{ok:false,text:'Test model',item:'file:test.safetensors',kind:'file',size:100}],links:[{file:'test.safetensors',size:100,folder:'models/vae/3D',url:'https://huggingface.co/test/resolve/main/test.safetensors'}]})}""")
 nd=page.locator('#needs-test');nd.locator('.nd-item').click();expect(nd.locator('.nd-ask')).to_contain_text('C:/ComfyUI/models/vae/3D/test.safetensors');nd.locator('.nd-no').click();assert not any(t=='item' for t,d in calls)
 nd.locator('.nd-item').click();nd.locator('.nd-pick').click();expect(nd.locator('.nd-ask')).to_contain_text('D:/Other/models/vae/3D/test.safetensors');nd.locator('.nd-yes').click();page.wait_for_timeout(200);assert ('item',{'page':'td','item':'file:test.safetensors','dir':'D:/Other/models'}) in calls
 nd.locator('.nd-folder').click();page.wait_for_timeout(100);assert any(t=='prep-loc' and d.get('open') for t,d in calls)
 assert not errors,errors
 b.close()
print('PASS: local manifest, source link, actual folder request, cancellation, alternate destination, shared 3D/icons/texture controls')
