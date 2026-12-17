"""Check manual + character-card image order without submitting a GPU job."""
import base64
import json
from email.parser import BytesParser
from email.policy import default
from playwright.sync_api import sync_playwright, expect

png64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7e0AAAAASUVORK5CYII='
png = base64.b64decode(png64)
card = {'id': 'test-rider', 'name': 'Rider', 'type': 'person', 'what': 'a motorcycle rider', 'features': 'black jacket',
        'images': [{'on': True, 'file': 'card-rider.png', 'url': 'data:image/png;base64,' + png64}], 'voice': None}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1500, 'height': 1000})
    page.route('**/api/refmodes', lambda route: route.fulfill(json=[card]))
    page.route('**/api/agent/status', lambda route: route.fulfill(json={'installed': True, 'running': True}))
    agent_requests = []
    answer = '```prompt\nintegrated_multimodal_description: @Rider rides beside the other character and says <d>[Russian]Так-то вам, ребята!</d>\noverall_soundscape: Clear speech and a quiet engine.\n```'
    def agent_reply(route):
        agent_requests.append(route.request.post_data_json)
        reply = answer if len(agent_requests) > 1 else answer.replace('integrated_multimodal_description:', 'For the target video, <Picture 3> is fully referenced.\nintegrated_multimodal_description:')
        events = [{'type': 'delta', 'text': reply}, {'type': 'done'}]
        route.fulfill(content_type='text/event-stream', body=''.join('data: ' + json.dumps(event) + '\n\n' for event in events))
    page.route('**/api/agent/chat', agent_reply)
    captured = []
    def capture(route):
        req = route.request
        msg = BytesParser(policy=default).parsebytes(('Content-Type: ' + req.headers['content-type'] + '\r\n\r\n').encode() + req.post_data_buffer)
        captured.append([(part.get_param('name', header='content-disposition'), part.get_filename(), part.get_content()) for part in msg.iter_parts()])
        route.fulfill(status=400, json={'error': 'Test capture: no GPU job submitted'})
    page.route('**/api/generate/accelerated*', capture)
    page.goto('http://127.0.0.1:8880', wait_until='networkidle')
    expect(page.locator('#view-presets')).to_have_class('view active')
    page.locator('#modeBar [data-dd="vid"]').hover()
    page.locator('#ddMenu [data-go="accelerated"]').click()
    page.locator('#view-accelerated .studio-home-continue').click()
    expect(page.locator('#acReadyLabel')).to_contain_text('всё готово')
    for selector, name in [('#acFirst', 'manual-first.png'), ('#acRef2', 'manual-second.png')]:
        page.locator(selector + ' input').set_input_files({'name': name, 'mimeType': 'image/png', 'buffer': png})
    page.locator('#acReferenceCards .rmb-add').click()
    page.locator('#rmPickM [data-id="test-rider"] .rmb-pick').click()
    page.locator('#rmPickM [data-x]').click()
    expect(page.locator('#acReferenceCards .rmb-chip')).to_contain_text('Rider')
    page.locator('#acPrompt').fill('Герой из карточки едет рядом с другим персонажем и говорит: Так-то вам, ребята!')
    page.wait_for_timeout(300)
    page.locator('#acAgent').click()
    expect(page.locator('#acAgentStatus')).to_contain_text('Промпт готов.')
    assert len(agent_requests) == 2, 'Invalid Picture link must be retried'
    assert agent_requests[0]['target'] == 'refs'
    context = agent_requests[0]['ctx']
    assert context['accelerated'] and context['manual_reference_count'] == 2
    assert context['image_refmodes'][0]['name'] == 'Rider'
    assert context['image_refmodes'][0]['features'] == 'black jacket'
    assert len(agent_requests[0]['messages'][0]['images']) == 3
    assert '@Rider' in page.locator('#acPrompt').input_value()
    page.locator('#acPreview .go').click()
    page.wait_for_timeout(300)
    assert captured, 'The form was blocked before submission'
    files = [(name, filename) for name, filename, _ in captured[0] if filename]
    assert files == [('first', 'manual-first.png'), ('ref2', 'manual-second.png'), ('ref3', 'card-rider.png')], files
    prompt = next(value for name, filename, value in captured[0] if name == 'prompt')
    assert '<Picture 3>' in prompt and 'black jacket' in prompt and '@Rider' not in prompt, prompt
    page.locator('#acAgentUndo').click()
    expect(page.locator('#acPrompt')).to_have_value('Герой из карточки едет рядом с другим персонажем и говорит: Так-то вам, ребята!')
    page.locator('#acFirst .x').click()
    agent_requests.clear()
    page.locator('#acAgent').click()
    expect(page.locator('#acAgentStatus')).to_contain_text('Промпт готов.')
    assert len(agent_requests) == 2
    assert agent_requests[0]['ctx']['manual_reference_count'] == 0
    assert '<Picture' not in page.locator('#acPrompt').input_value()
    assert '@Rider' in page.locator('#acPrompt').input_value()
    page.locator('#acAgentUndo').click()
    page.route('**/api/agent/status', lambda route: route.fulfill(json={'installed': False}))
    page.locator('#acAgent').click()
    expect(page.locator('#acAgentStatus')).to_contain_text('Агент ещё не настроен')
    expect(page.locator('#acAgentSetup')).to_be_visible()
    expect(page.locator('#acPrompt')).to_have_value('Герой из карточки едет рядом с другим персонажем и говорит: Так-то вам, ребята!')
    print('PASS: agent button, context and photos, in-place rewrite, undo, two manual references + card numbering; mock agent only, no GPU job submitted')
    browser.close()
