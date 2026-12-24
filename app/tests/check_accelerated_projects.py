"""Real browser close/reopen, project ZIP and media restore. No GPU or real project folders."""
import base64
import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1] / 'build/accelerated-check'
PNG64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7e0AAAAASUVORK5CYII='
PNG = base64.b64decode(PNG64)
CARD = {'id': 'dog-character', 'name': 'DogHero', 'type': 'character', 'what': 'a cartoon dog', 'features': 'red collar',
        'images': [{'on': True, 'file': 'dog.png', 'url': 'data:image/png;base64,' + PNG64}], 'voice': None}

def start(p, profile, cards):
    ctx = p.chromium.launch_persistent_context(str(profile), headless=True, viewport={'width': 1500, 'height': 1000}, accept_downloads=True)
    page = ctx.pages[0]
    page.route('**/api/refmodes', lambda route: route.fulfill(json=cards))
    page.route('**/api/generate/accelerated*', lambda route: route.fulfill(status=400, json={'error': 'test only'}))
    page.goto('http://127.0.0.1:8880', wait_until='networkidle')
    expect(page.locator('#view-presets')).to_have_class('view active')
    page.locator('#modeBar [data-dd="vid"]').hover()
    page.locator('#ddMenu [data-go="accelerated"]').click()
    expect(page.locator('#view-accelerated .studio-home-new')).to_be_visible()
    return ctx, page

with tempfile.TemporaryDirectory(prefix='project-test-', dir=ROOT) as temp, sync_playwright() as p:
    temp = Path(temp)
    assert temp.resolve().is_relative_to(ROOT.resolve())
    ctx, page = start(p, temp / 'profile', [CARD])
    page.evaluate("newWorkspaceProject=async()=>({id:'testproject123',name:'Test project',folder:'Test project'})")
    page.locator('#view-accelerated .studio-home-new').click()
    expect(page.locator('#view-accelerated .studio-project-name')).to_have_text('Test project')
    for sel, name in [('#acFirst', 'first.png'), ('#acRef2', 'second.png')]:
        page.locator(sel + ' input').set_input_files({'name': name, 'mimeType': 'image/png', 'buffer': PNG})
    page.locator('#acReferenceCards .rmb-add').click()
    page.locator('#rmPickM [data-id="dog-character"] .rmb-pick').click()
    page.locator('#rmPickM [data-x]').click()
    page.locator('#acPrompt').fill('@DogHero runs beside the motorcycle and says hello.')
    page.wait_for_function("async()=>{const d=await WIP.get('accelerated/active');return d?.media.acRef2?.name==='second.png'&&d.cards.length===1&&d.settings.prompt.includes('@DogHero');}")
    page.evaluate("chooseProjectDestination=async()=>({name:'Test.h3fast'})")
    with page.expect_download() as dl:
        page.locator('#acSaveProject').click()
    archive = temp / 'Test.h3fast'
    dl.value.save_as(archive)
    ctx.close()

    # No cards remain in the external bank: the project's own photo snapshot must survive.
    ctx, page = start(p, temp / 'profile', [])
    page.locator('#view-accelerated .organizer-card').filter(has_text='Test project').get_by_role('button',name='Продолжить').click()
    expect(page.locator('#acPrompt')).to_have_value('@DogHero runs beside the motorcycle and says hello.')
    page.wait_for_function("document.querySelector('#acFirst')._file?.name==='first.png'&&document.querySelector('#acRef2')._file?.name==='second.png'")
    expect(page.locator('#acReferenceCards .rmb-chip')).to_contain_text('DogHero')
    expect(page.locator('#acReferenceSummary')).to_contain_text('Picture 3')
    expect(page.locator('#view-accelerated .studio-project-name')).to_have_text('Test project')
    page.locator('#acFirst .x').click()
    page.locator('#acPrompt').fill('Changed after saving')
    page.locator('#view-accelerated .studio-projects-back').click()
    with page.expect_file_chooser() as chooser:
        page.locator('#view-accelerated .studio-home-load').click()
    chooser.value.set_files(archive)
    page.locator('.modal [data-y]').click()
    expect(page.locator('#acPrompt')).to_have_value('@DogHero runs beside the motorcycle and says hello.')
    page.wait_for_function("document.querySelector('#acFirst')._file?.name==='first.png'&&document.querySelector('#acRef2')._file?.name==='second.png'")
    expect(page.locator('#acReferenceCards .rmb-chip')).to_contain_text('DogHero')
    ctx.close()
    print('PASS: project start, save/load ZIP, browser close/reopen, two images and embedded character photos restored without bank; no GPU job')
