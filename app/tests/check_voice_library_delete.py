"""Voice Library card actions in a clean browser with simulated API, no real audio or data deletion."""
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ui=Path(__file__).parents[1]/'ui'
items=[{'id':'take1.wav','name':'Голос 1','date':'2026-12-14T23:46:00','url':'/api/voice/out/take1.wav'},{'id':'take2.wav','name':'Голос 2','date':'2026-12-14T23:47:00','url':'/api/voice/out/take2.wav'}]
with sync_playwright() as p:
 b=p.chromium.launch(headless=True);page=b.new_page(viewport={'width':1600,'height':900});page.set_default_timeout(10000)
 errors=[];deleted=[];fail=True
 page.on('pageerror',lambda e:errors.append(e.stack))
 def route(r):
  u=r.request.url
  if u.endswith('/ui/accelerated.js'):r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
  elif '/api/voice/takes/' in u and r.request.method=='DELETE':
   ident=u.rsplit('/',1)[-1];deleted.append(ident)
   if fail:r.fulfill(status=500,json={'error':'locked'})
   else:items[:]=[it for it in items if it['id']!=ident];r.fulfill(json={'ok':True})
  elif '/api/voice/takes' in u:r.fulfill(json=items)
  elif '/api/voice/out/' in u:r.fulfill(status=404,body='')
  elif '/api/voice/saved' in u:r.fulfill(json=[])
  elif '/api/td/library' in u:r.fulfill(json=[{'name':'result.obj','path':'result.obj','date':0,'size':42}])
  elif '/api/status' in u:r.fulfill(json={'online':True,'engine':'external','models':[],'modes':['video'],'setup_done':True,'configured':True})
  elif '/api/llmapi' in u:r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
  elif any(x in u for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list']):r.fulfill(json=[])
  elif '/api/reflab/presets' in u:r.fulfill(json={'types':{},'presets':{'character':{},'object':{},'location':{}},'mine':[]})
  elif '/api/' in u:r.fulfill(json={})
  elif '/ui/' in u:r.fulfill(status=404,body='')
  else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
 page.route('**/*',route);page.goto('http://voice-library-test.local',wait_until='domcontentloaded');page.wait_for_timeout(3000);page.evaluate("goTo('library')")
 page.locator('#libFilter [data-f=voicelab]').click();lib=page.locator('#lib');expect(lib.locator('[data-voice-delete]')).to_have_count(2)
 card=lib.locator('.li').filter(has_text='Голос 1');expect(card.locator('a[download]')).to_have_attribute('download','Голос 1.wav');card.locator('p').click()
 card.get_by_role('button',name='Удалить Голос 1').click();expect(page.locator('.modal').filter(has_text='Удалить аудиорезультат')).to_contain_text('без возможности восстановления');page.locator('.modal [data-n]').click();assert not deleted;expect(card).to_be_visible()
 card.get_by_role('button',name='Удалить Голос 1').click();page.locator('.modal [data-y]').click();page.wait_for_timeout(250);assert deleted==['take1.wav'];expect(card).to_be_visible()
 fail=False;card.get_by_role('button',name='Удалить Голос 1').click();page.locator('.modal [data-y]').click();expect(lib.locator('[data-voice-delete]')).to_have_count(1);expect(lib).to_contain_text('Голос 2');assert deleted==['take1.wav','take1.wav']
 page.locator('#libFilter [data-f=td]').click();expect(lib).to_contain_text('result.obj');expect(lib.locator('[data-voice-delete]')).to_have_count(0);lib.locator('p').click()
 page.locator('#libFilter [data-f=voicelab]').click();expect(lib.locator('[data-voice-delete]')).to_have_count(1);assert not errors,errors
 b.close()
print('PASS: Voice Lab library delete/confirmation/cancel/failure/retry, other result preserved, 3D unaffected')
