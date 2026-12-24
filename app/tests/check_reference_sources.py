"""Exercise real scene inputs and shared media chooser with isolated fake library files."""
import base64
import io
import wave
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ui = Path(__file__).parents[1] / 'ui'
png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==')
buf = io.BytesIO()
with wave.open(buf, 'wb') as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(8000)
    w.writeframes(b'\0\0' * 8000)
wav = buf.getvalue()

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.set_default_timeout(8000)
    failed = {'image': False}

    def route(r):
        url = r.request.url
        if '/fixtures/' in url:
            if failed['image'] and '/one.png' in url:
                r.fulfill(status=404, body='missing')
            elif url.endswith('.wav'):
                r.fulfill(body=wav, content_type='audio/wav')
            else:
                r.fulfill(body=png, content_type='image/png')
        elif '/api/voice/takes' in url:
            r.fulfill(json=[{'id': 'take.wav', 'name': 'Voice Lab sample', 'url': '/fixtures/voice.wav'}])
        elif '/api/status' in url:
            r.fulfill(json={'online': False, 'engine': 'external', 'models': [], 'modes': [], 'configured': True, 'setup_done': True})
        elif any(x in url for x in ['/api/library', '/api/refmodes', '/api/results/projects', '/api/long/project?list']):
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
    page.goto('http://reference-test.local/', wait_until='domcontentloaded')
    page.wait_for_function("document.querySelector('#view-long .sc')?._sceneRm")
    page.wait_for_load_state('networkidle')
    page.wait_for_function("['long','rhlong','clip','rhclip','actionsc','rhactionsc'].every(m => document.querySelector('#view-'+m)._restoring === false)")
    page.evaluate('''() => {
      LIB.length = 0;
      for (const [id,kind,extra] of [['one','image',{}],['two','image',{}],['audio','audio',{}],
        ['video','video',{}],['trash','image',{trashed:true}],['gone','image',{missing:true}],['mesh','model',{}]])
        LIB.push(normItem({id,kind,url:'/fixtures/'+id+(kind==='audio'?'.wav':'.png'),ext:kind==='audio'?'wav':'png',label:id,...extra}));
    }''')
    modal = page.locator('#picSrc')

    def open_input(selector):
        page.locator(selector).first.evaluate('(el) => el.click()')
        expect(modal).to_be_visible()
        expect(modal.locator('[data-s="pc"]')).to_have_count(1)
        modal.locator('[data-s="lib"]').click()
        expect(modal.locator('h3')).to_have_text('Выбрать файл')

    # Every local/cloud scene implementation, including music clips and action scenes.
    for mode in ['long', 'rhlong', 'clip', 'rhclip', 'actionsc', 'rhactionsc']:
        selector = f'#view-{mode} .sc-img input'
        open_input(selector)
        expect(modal.locator('[data-media]')).to_have_count(3)  # 2 pictures + last frame of video
        modal.get_by_role('button', name='☐ one', exact=True).click()
        modal.get_by_role('button', name='☐ two', exact=True).click()
        modal.locator('[data-add-selected]').click()
        expect(modal).to_be_hidden()
        assert page.evaluate("mode => [...document.querySelectorAll('#view-'+mode+' .sc')].map(c=>c._files.length)", mode)[:2] == [2, 0]

    # Scene voice samples retain the ordinary duration validation and only affect this scene.
    for mode in ['long', 'rhlong']:
        page.locator(f'#view-{mode} .sc-samp .sc-sl button').first.evaluate('(el)=>el.click()')
        expect(modal).to_be_visible()
        modal.locator('[data-s="lib"]').click()
        expect(modal.locator('[data-media]')).to_have_count(2)  # library audio and Voice Lab
        modal.get_by_role('button', name='Добавить · Voice Lab sample', exact=True).click()
        expect(modal).to_be_hidden()
        page.wait_for_function("mode => document.querySelector('#view-'+mode+' .sc')._samp.length === 1", arg=mode)
        assert page.evaluate("mode => document.querySelectorAll('#view-'+mode+' .sc')[1]._samp.length", mode) == 0

    # Computer selection must open the native picker once, without looping back to the modal.
    page.locator('#view-long .sc-img input').first.evaluate('(el)=>el.click()')
    with page.expect_file_chooser() as chooser:
        modal.locator('[data-s="pc"]').click()
    chooser.value.set_files({'name': 'local.png', 'mimeType': 'image/png', 'buffer': png})
    expect(modal).to_be_hidden()
    page.wait_for_function("document.querySelector('#view-long .sc')._files.length === 3")

    # Failed downloads leave the existing scene references intact and report the error.
    failed['image'] = True
    open_input('#view-long .sc-img input')
    modal.get_by_role('button', name='☐ one', exact=True).click()
    modal.locator('[data-add-selected]').click()
    expect(modal.locator('[role=status]')).to_contain_text('Не удалось')
    assert page.evaluate("document.querySelector('#view-long .sc')._files.length") == 3
    modal.locator('[data-x]').click()

    # Generic dynamic RH reference fields use the same source chooser and bubble change.
    page.evaluate('''() => {
      const host=document.createElement('label'); host.className='rh-drop';
      host.innerHTML='<input id="testRhVideo" type="file" accept="video/*" hidden>';
      document.body.append(host); window.rhChanges=0;
      host.addEventListener('change',()=>window.rhChanges++);
    }''')
    open_input('#testRhVideo')
    expect(modal.locator('[data-media]')).to_have_count(1)
    modal.get_by_role('button', name='Добавить · video', exact=True).click()
    expect(modal).to_be_hidden()
    assert page.evaluate('rhChanges') == 1
    browser.close()
print('PASS: local/RH studio, clip and action scene images; multi-select; isolated voice samples and Voice Lab; PC picker; failed download preserves refs; dynamic RH video input.')
