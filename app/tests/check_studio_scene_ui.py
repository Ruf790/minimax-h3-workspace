"""Load the complete UI with fake APIs; verify scene card controls mount without initialization errors."""
from pathlib import Path
from email.parser import BytesParser
from email.policy import default
from playwright.sync_api import sync_playwright, expect

ui = Path(__file__).parents[1] / 'ui'
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.set_default_timeout(5000)
    errors = []
    exports = []
    page.on('pageerror', lambda e: errors.append(e.stack))

    def route(r):
        url = r.request.url
        if url.endswith('/ui/accelerated.js'):
            r.fulfill(body=(ui / 'accelerated.js').read_text(encoding='utf-8'), content_type='text/javascript')
        elif '/api/' in url:
            if '/api/montage_ff' in url or '/api/montage' in url:
                message = BytesParser(policy=default).parsebytes(('Content-Type: ' + r.request.headers['content-type'] + '\r\n\r\n').encode() + r.request.post_data_buffer)
                exports.append({part.get_param('name', header='content-disposition'): part.get_content() for part in message.iter_parts()})
                r.fulfill(json={'prompt_id': 'test-export'})
            elif '/api/ffmpeg' in url:
                r.fulfill(json={'ok': True})
            elif any(x in url for x in ['/api/library', '/api/refmodes', '/api/long/project?list', '/api/results/projects']):
                r.fulfill(json=[])
            elif '/api/status' in url:
                r.fulfill(json={'online': False, 'engine': 'external', 'models': [], 'modes': [], 'setup_done': True, 'configured': True})
            elif '/api/llmapi' in url:
                r.fulfill(json={'services': {'openrouter': {'title': 'Test', 'keyurl': '', 'model': ''}}, 'profiles': []})
            elif '/api/reflab/presets' in url:
                r.fulfill(json={'types': {}, 'presets': {'character': {}, 'object': {}, 'location': {}}, 'mine': []})
            elif '/api/reflab/runs' in url:
                r.fulfill(json=[])
            else:
                r.fulfill(json={})
        elif '/ui/' in url:
            r.fulfill(status=404, body='')
        else:
            r.fulfill(body=(ui / 'index.html').read_text(encoding='utf-8'), content_type='text/html')

    page.route('**/*', route)
    page.goto('http://studio-test.local/', wait_until='domcontentloaded')
    page.wait_for_function("document.querySelector('#view-long .sc')?._sceneRm")
    for mode in ['long', 'rhlong']:
        assert page.evaluate('''mode => [...document.querySelectorAll('#view-' + mode + ' .sc')].every(c => !!c._sceneRm)''', mode)
        assert page.locator('#view-' + mode + ' .sc-rmb .rmb-add').count() >= 1
        assert page.locator('#view-' + mode + ' .card-h .ag-open').count() == 0
        assert page.locator('#view-' + mode + ' .st-split').count() == 1
        assert page.locator('#view-' + mode + ' .sc-rw').count() >= 1
    page.wait_for_load_state('networkidle')
    page.wait_for_function("document.querySelector('#view-long')._restoring === false")
    page.evaluate('''() => {
        window.pywebview = {api:{save_video:async()=>true}};
        LIB.push(normItem({id:'single-test',mode:'long',kind:'video',url:'/api/file/single-test',len:12,res:'640×360',date:'2026-12-22'}));
        goTo('montage'); montageSetProject(null); montageLoad(['single-test'], null);
    }''')
    page.locator('#view-montage .mt-go').click()
    expect(page.locator('#mtSaveDlg')).to_be_visible()
    assert 'Увелич' not in page.locator('#mtSaveDlg').inner_text()
    page.locator('#mtSaveDlg [data-y]').click()
    page.wait_for_function("promptHandlers.has('test-export')")
    assert len(exports) == 1 and exports[0]['ids'] == '["single-test"]', exports
    page.evaluate('''() => {
        const item = normItem({id:'exported-test',mode:'montage',kind:'video',url:'/api/file/exported-test',len:12,res:'640×360',date:'2026-12-22'});
        LIB.push(item); promptHandlers.get('test-export')({type:'done',prompt_id:'test-export',item});
    }''')
    expect(page.locator('#view-montage #mtSave')).to_be_visible()
    assert page.locator('#view-montage #mtUp').count() == 0
    page.evaluate('''() => {
        window.openUpscale = (item,file,options) => {window.testUpscale = {item,options};};
        document.querySelector('#view-montage .mt-item').click();
    }''')
    page.locator('#view-montage .mt-up-selected').click()
    assert page.evaluate('testUpscale.item.id') == 'single-test'
    page.evaluate('''() => testUpscale.options.onDone({id:'upscaled-test',kind:'video',mode:'upscale',url:'/api/file/upscaled-test',len:12,res:'1280×720',date:'2026-12-22'})''')
    expect(page.locator('#view-montage .mt-status')).to_contain_text('заменён увеличенной версией')
    assert page.locator('#view-montage .mt-item video').get_attribute('src').startswith('/api/file/upscaled-test')
    assert page.evaluate("!!byId('single-test')")
    assert not errors, errors
    browser.close()
print('PASS: complete UI initializes; local/cloud scene Reference Mode and dedicated Agent controls; single-clip export reaches backend; save dialog/result have no whole-video upscale offer.')
