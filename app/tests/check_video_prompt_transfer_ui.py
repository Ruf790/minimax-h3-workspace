"""Exercise the actual Video2Prompt UI in an isolated browser with fake API data."""
import json
import re
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

html = (Path(__file__).parents[1] / 'ui' / 'index.html').read_text(encoding='utf-8')
script = next(s for s in re.findall(r'<script[^>]*>([\s\S]*?)</script>', html)
              if "const root = $('#view-v2p')" in s)
bootstrap = """
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
window.notices = []; window.transfers = [];
const toast = text => notices.push(text);
const setGenerating = () => {};
const newWorkspaceProject = async () => ({id: 'new', name: 'New project'});
const studio = $('#view-long'); studio._run = 'old';
studio._videoPromptProjects = () => [{run: 'old', studioProject: {id: 'old', name: 'Existing project'}}];
studio._importVideoPrompts = async (scenes, destination) => transfers.push({scenes, destination});
"""

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    state = {'parts': [[i * 10, (i + 1) * 10] for i in range(11)],
             'texts': [f'Prompt {i + 1}' for i in range(11)]}

    def route(request):
        if '/api/v2p/last' in request.request.url:
            request.fulfill(json=state if request.request.method == 'GET' else {})
        elif '/api/' in request.request.url:
            request.fulfill(json={})
        else:
            request.fulfill(body='<section id="view-long"></section><section id="view-v2p"></section>',
                            content_type='text/html')

    page.route('**/*', route)
    page.goto('http://video-prompt.test/')
    page.add_script_tag(content=bootstrap)
    page.add_script_tag(content=script)
    button = page.locator('.v-to-studio')
    expect(page.locator('.v-out')).to_have_count(11)
    expect(button).to_be_enabled()
    page.locator('.v-out').nth(3).fill('  Edited prompt\n<Picture 2> reference.')
    button.click()
    expect(page.locator('dialog')).to_be_visible()
    expect(button).to_be_disabled()
    page.get_by_role('button', name='Отмена', exact=True).click()
    assert page.evaluate('transfers.length') == 0
    expect(button).to_be_enabled()
    button.click()
    page.locator('.v-destination').select_option('old')
    page.get_by_role('button', name='Продолжить', exact=True).click()
    page.wait_for_function('transfers.length === 1')
    result = page.evaluate('transfers[0]')
    assert result['destination'] == {'run': 'old'}
    assert len(result['scenes']) == 11
    assert result['scenes'][3]['prompt'] == '  Edited prompt\n<Picture 2> reference.'
    assert all(s['sec'] == 10 for s in result['scenes'])
    button.click()
    page.get_by_role('button', name='Продолжить', exact=True).click()
    page.wait_for_function('transfers.length === 2')
    assert page.evaluate('transfers[1].destination.project.id') == 'new'
    page.locator('.v-out').nth(0).fill('')
    button.click()
    assert page.evaluate('transfers.length') == 2
    assert 'пустые части' in page.evaluate('notices.at(-1)')
    state.update(parts=[[0, 12]], texts=['Short prompt'])
    page.reload()
    page.add_script_tag(content=bootstrap)
    page.add_script_tag(content=script)
    expect(page.locator('.v-out')).to_have_count(1)
    page.locator('.v-to-studio').click()
    page.get_by_role('button', name='Продолжить', exact=True).click()
    page.wait_for_function('transfers.length === 1')
    assert page.evaluate('transfers[0].scenes[0].sec') == 12
    assert not errors, json.dumps(errors, ensure_ascii=False)
    browser.close()
print('PASS: actual UI, 11 parts, edited text, cancel, choose existing/new project, empty part guard, short single prompt; no browser errors.')
