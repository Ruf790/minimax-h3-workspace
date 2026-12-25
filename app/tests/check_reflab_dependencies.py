"""Click through Reference Studio with isolated browser data and simulated model state."""
from pathlib import Path
import sys,io
from PIL import Image
from playwright.sync_api import sync_playwright,expect
sys.path.insert(0,str(Path(__file__).parents[1]))
import reflab,catalog
ui=Path(__file__).parents[1]/'ui';folder='D:/My Comfy/models'
entries=[catalog.model_entry(r,catalog.DEFAULT_CHOICE[r]) for r in catalog.MODE_ROLES['refs']]
missing=entries[-1]['role'];s=io.BytesIO();Image.new('RGB',(64,64),'blue').save(s,'PNG');pic=s.getvalue()
with sync_playwright() as p:
 b=p.chromium.launch(headless=True);page=b.new_page(viewport={'width':1600,'height':900});page.set_default_timeout(10000)
 errors=[];downloads=[];generated=[];locs=[];ready=False
 page.on('pageerror',lambda e:errors.append(e.stack))
 def route(r):
  u=r.request.url
  if u.endswith('/ui/accelerated.js'):r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
  elif '/api/reflab/presets' in u:r.fulfill(json={'types':reflab.TYPES,'presets':reflab.PRESETS,'mine':[]})
  elif '/api/models/location' in u:
   d=r.request.post_data_json;locs.append(d)
   files=[{**e,'have':ready or e['role']!=missing,'checked':True,'optional':False,'selected':e['name'],'target':folder+'/'+e['category']+'/'+e['file'],'path':folder+'/'+e['category']+'/'+e['file'] if ready or e['role']!=missing else '', 'page':e['url'].replace('/resolve/','/blob/')} for e in entries]
   r.fulfill(json={'local':True,'managed':False,'folder':folder,'files':files if d.get('mode') else [folder+'/'+entries[-1]['category']+'/'+entries[-1]['file']],'ok':True})
  elif '/api/models/download' in u:downloads.append(r.request.post_data_json);r.fulfill(json={'ok':True,'folder':folder})
  elif '/api/reflab/prompt' in u:r.fulfill(json={'prompt':'Test','seconds':8})
  elif '/api/generate/refs' in u:generated.append(r.request.post_data_buffer);r.fulfill(json={'prompt_id':'fixture-ref','seed':123})
  elif '/api/reflab/runs' in u and r.request.method=='POST':r.fulfill(json={'id':'fixture-run'})
  elif '/api/status' in u:r.fulfill(json={'online':True,'engine':'external','models':[],'modes':['video'],'setup_done':True,'configured':True})
  elif '/api/llmapi' in u:r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
  elif any(x in u for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list']):r.fulfill(json=[])
  elif '/api/' in u:r.fulfill(json={})
  elif '/ui/' in u:r.fulfill(status=404,body='')
  else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
 page.route('**/*',route);page.goto('http://reflab-test.local',wait_until='domcontentloaded');page.wait_for_timeout(3000);page.evaluate("goTo('reflab')")
 v=page.locator('#view-reflab');v.locator('#rlFile').set_input_files({'name':'test.png','mimeType':'image/png','buffer':pic});expect(v.locator('.rl-pic')).to_have_count(1)
 v.locator('[data-a=go]').click();expect(v.locator('.rl-ref-deps')).to_be_visible();expect(v.locator('.rl-ref-deps summary')).to_contain_text('4 / 5');expect(v.locator('.rl-ref-deps')).to_contain_text(entries[-1]['file']);assert not generated
 v.locator('[data-a=ref-download]').click();expect(page.get_by_text('Куда сохранить модели?')).to_be_visible();page.locator('.modal [data-n]').click();assert not downloads
 v.locator('[data-a=ref-download]').click();expect(page.get_by_text('Куда сохранить модели?')).to_be_visible();expect(page.get_by_text(folder,exact=True)).to_be_visible();page.locator('.modal [data-y]').click();page.wait_for_timeout(200);assert downloads==[{'roles':[missing],'folder':folder,'confirmed_folder':folder}],downloads
 ready=True;page.evaluate("onMdl({state:'done',label:'Готово'})");expect(v.locator('.rl-ref-deps')).to_have_count(0);expect(v.locator('#rlMsg')).to_contain_text('Модели готовы');expect(v.locator('.rl-pic')).to_have_count(1)
 v.locator('[data-a=go]').click();page.wait_for_timeout(500);assert len(generated)==1 and not errors,(len(generated),errors)
 b.close()
print('PASS: incomplete dependencies, cancel, exact path, missing-only request, recovery & actual Generate click with simulated API')
