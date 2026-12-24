"""Model panels recover from a stale missing-file result without reloading user data."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ui = Path(__file__).parents[1] / 'ui'
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.set_default_timeout(8000)
    state = {'have': False, 'requests': 0}

    def route(r):
        url = r.request.url
        if '/api/models/compat?' in url:
            state['requests'] += 1
            r.fulfill(json={'name': 'qwen.safetensors', 'notes': [], 'custom': [],
                            'loras': [{'name': 'qwen-image-2.1-outpaint-v2.safetensors',
                                       'title': 'Outpaint', 'have': state['have']}]})
        elif '/api/status' in url:
            r.fulfill(json={'online': False, 'engine': 'external', 'models': [],
                            'modes': [], 'setup_done': True, 'configured': True})
        elif any(x in url for x in ['/api/library', '/api/refmodes', '/api/long/project?list', '/api/results/projects']):
            r.fulfill(json=[])
        elif '/api/llmapi' in url:
            r.fulfill(json={'services': {}, 'profiles': []})
        elif '/api/reflab/presets' in url:
            r.fulfill(json={'types': {}, 'presets': {}, 'mine': []})
        elif '/api/' in url:
            r.fulfill(json={})
        elif url.endswith('/ui/accelerated.js'):
            r.fulfill(body=(ui / 'accelerated.js').read_text(encoding='utf-8'), content_type='text/javascript')
        elif '/ui/' in url:
            r.fulfill(status=404, body='')
        else:
            r.fulfill(body=(ui / 'index.html').read_text(encoding='utf-8'), content_type='text/html')

    page.route('**/*', route)
    page.goto('http://model-status-test.local/', wait_until='domcontentloaded')
    page.evaluate("goTo('qwen')")
    panel = page.locator('#view-qwen .mdl-pick')
    expect(panel.locator('.mp-l.no')).to_have_count(1)
    page.wait_for_load_state('networkidle')
    state['have'] = True
    page.evaluate("document.querySelector('#view-qwen .mdl-pick').dataset.open = '0'")
    panel.locator('.mp-head').click()
    expect(panel.locator('.mp-l.no')).to_have_count(0)
    expect(panel.locator('.mp-bs')).to_have_count(1)

    state['have'] = False
    page.evaluate("mdlSyncStatus({models:[{role:'outpaint_lora',name:'outpaint',have:false}]})")
    expect(panel.locator('.mp-l.no')).to_have_count(1)
    state['have'] = True
    page.evaluate("mdlSyncStatus({models:[{role:'outpaint_lora',name:'outpaint',have:true}]})")
    expect(panel.locator('.mp-l.no')).to_have_count(0)
    page.wait_for_load_state('networkidle')
    requests = state['requests']
    page.evaluate("mdlSyncStatus({models:[{role:'outpaint_lora',name:'outpaint',have:true}]})")
    page.wait_for_timeout(100)
    assert state['requests'] == requests, 'Unchanged status should not re-render editable controls'
    browser.close()
print('PASS: stale missing-file warning clears on reopening and model-status change; unchanged status preserves controls.')
