"""Real image panel clicks, synthetic images and simulated queue events. No generator or paid API."""
from pathlib import Path
from email import policy
from email.parser import BytesParser
from PIL import Image
import io,json
from playwright.sync_api import sync_playwright,expect
ui=Path(__file__).parents[1]/'ui';s=io.BytesIO();Image.new('RGB',(64,96),'blue').save(s,'PNG');pic=s.getvalue()
def parse(req):
 message=BytesParser(policy=policy.default).parsebytes(('Content-Type: '+req.headers['content-type']+'\r\nMIME-Version: 1.0\r\n\r\n').encode()+req.post_data_buffer)
 return {part.get_param('name',header='content-disposition'):part.get_payload(decode=True) for part in message.iter_parts()}
with sync_playwright() as p:
 b=p.chromium.launch(headless=True);page=b.new_page(viewport={'width':1600,'height':900});page.set_default_timeout(10000)
 errors=[];sent=[];stops=[];agents=[];page.on('pageerror',lambda e:errors.append(e.stack))
 def route(r):
  u=r.request.url
  if '/sample-' in u:r.fulfill(body=pic,content_type='image/png')
  elif u.endswith('/ui/accelerated.js'):r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
  elif '/api/generate/' in u:sent.append(parse(r.request));r.fulfill(json={'prompt_id':'v'+str(len(sent))})
  elif '/api/interrupt' in u:stops.append(r.request.post_data_json);r.fulfill(json={'ok':True})
  elif '/api/agent/chat' in u:agents.append(u);r.fulfill(json={})
  elif '/api/ideogram/status' in u:r.fulfill(json={'online':True,'samplers':['euler'],'files':[]})
  elif '/api/status' in u:r.fulfill(json={'online':True,'engine':'external','models':[],'modes':['krea','qwen','ideogram'],'setup_done':True,'configured':True})
  elif '/api/llmapi' in u:r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
  elif any(x in u for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs','/api/long/project?list']):r.fulfill(json=[])
  elif '/api/reflab/presets' in u:r.fulfill(json={'types':{},'presets':{'character':{},'object':{},'location':{}},'mine':[]})
  elif '/api/' in u:r.fulfill(json={})
  elif '/ui/' in u:r.fulfill(status=404,body='')
  else:r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
 page.route('**/*',route);page.goto('http://variants-test.local',wait_until='domcontentloaded');page.wait_for_timeout(3000)
 def open_view(mode):page.evaluate("m=>{goTo(m);document.querySelector('#view-'+m)._showStudioEditor?.()}",mode);return page.locator('#view-'+mode)
 def event(i,typ,**extra):page.evaluate('(m)=>{qHandle(m);promptHandlers.get(m.prompt_id)?.(m)}',{'type':typ,'prompt_id':'v'+str(i),**extra})
 def done(i,mode):event(i,'done',item={'id':'result'+str(i),'mode':mode,'kind':'image','url':'/sample-'+str(i)+'.png','seed':int(sent[i-1]['seed']) if 'seed' in sent[i-1] else 0,'date':'2026-12-24T11:42:00Z','prompt':'test'})
 k=open_view('krea');expect(k.locator('.ip-variants')).to_be_visible();k.locator('.kr-prompt').fill('Original prompt');k.locator('.kr-seed details summary').click();k.locator('.kr-seed [data-sf=\"1\"]').click();k.locator('.kr-seed [data-seedin]').fill('123456789');k.locator('.ip-variants [data-variants="4"]').click();expect(k.locator('.ip-go')).to_contain_text('4 варианта');k.locator('.ip-go').click();expect(k.locator('.ip-status')).to_contain_text('Вариант 1 из 4');page.wait_for_timeout(150);assert len(sent)==1
 # Freeze the base form: edits during the series cannot affect subsequent variants.
 k.locator('.kr-prompt').fill('Changed draft')
 for i in range(1,5):
  page.wait_for_timeout(150);assert len(sent)==i;event(i,'stage',stage='sample',step=2,max=4);expect(k.locator('.ip-status')).to_contain_text(f'Вариант {i} из 4');done(i,'krea')
  if i<4:expect(k.locator('.ip-status')).to_contain_text(f'Вариант {i+1} из 4');expect(k.locator('.ip-series-grid button')).to_have_count(i)
 expect(k.locator('.ip-status')).to_contain_text('4 из 4');expect(k.locator('.ip-series-grid button')).to_have_count(4)
 assert len(set(x['seed'] for x in sent))==4 and all(x['prompt']==b'Original prompt' and x['seed']!=b'123456789' for x in sent),sent
 k.locator('.ip-series-grid [data-series-id=result2]').click();expect(k.locator('.ip-res')).to_have_attribute('src','/sample-2.png');expect(k.locator('.ip-acts')).to_be_visible()
 # Prompt-list mode must remain separate; return to single prompt.
 k.locator('.kr-bm [data-b="1"]').click();expect(k.locator('.ip-variants')).to_be_hidden();k.locator('.kr-bm [data-b="0"]').click();expect(k.locator('.ip-variants')).to_be_visible()
 # Stop the second series after one completed image; no later requests.
 k.locator('.ip-variants [data-variants="3"]').click();k.locator('.ip-go').click();expect(k.locator('.ip-status')).to_contain_text('Вариант 1 из 3');page.wait_for_timeout(150);done(5,'krea');expect(k.locator('.ip-status')).to_contain_text('Вариант 2 из 3');page.wait_for_timeout(150);k.locator('.ip-stop').click();page.wait_for_timeout(150);assert stops==[{'prompt_id':'v6'}];event(6,'interrupted');expect(k.locator('.ip-status')).to_contain_text('готово 1 из 3');assert len(sent)==6;expect(k.locator('.ip-series-grid button')).to_have_count(1)
 # Edit with a reference file: two requests must use the same source bytes and prompt.
 q=open_view('qwen');q.locator('.qw-kind [data-k=edit]').click();q.locator('#qwDrop input').set_input_files({'name':'source.png','mimeType':'image/png','buffer':pic});q.locator('.qw-prompt').fill('Make it orange');q.locator('.ip-variants [data-variants="2"]').click();q.locator('.ip-go').click();expect(q.locator('.ip-status')).to_contain_text('Вариант 1 из 2');page.wait_for_timeout(150);done(7,'qwen');expect(q.locator('.ip-status')).to_contain_text('Вариант 2 из 2');page.wait_for_timeout(150);done(8,'qwen');expect(q.locator('.ip-status')).to_contain_text('2 из 2');assert sent[6]['image']==sent[7]['image']==pic and sent[6]['prompt']==sent[7]['prompt'] and sent[6]['seed']!=sent[7]['seed']
 q.locator('.qw-kind [data-k=story]').click();expect(q.locator('.ip-variants')).to_be_hidden();expect(q.locator('.ip-series-results')).to_be_hidden()
 k=open_view('krea');k.locator('.ip-variants [data-variants=\"1\"]').click();k.locator('.ip-go').click();page.wait_for_timeout(250);assert sent[8]['seed']==b'123456789',sent[8];done(9,'krea');expect(k.locator('.ip-status')).to_contain_text('Готово');assert not errors and not agents,(errors,agents)
 b.close()
print('PASS: 4 T2I variants, unique seeds, frozen prompt, choice, cancellation, 2 edit variants with same reference, story and batch unaffected')
