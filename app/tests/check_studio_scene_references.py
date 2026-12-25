"""Scene Reference Mode isolation, numbering, validation and portable snapshots; no GPU jobs."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

html = (Path(__file__).parents[1] / 'ui/index.html').read_text(encoding='utf-8')
simple = html[html.index('function sceneHasOwnReferences('):html.index('\n{\n  const hv =', html.index('function sceneHasOwnReferences('))]
picker = html[html.index('function rmPickCards('):html.index('function sceneHasOwnReferences(')]
scope_functions = html[html.index('  function rmPlan('):html.index('  function rmPaint()', html.index('  function rmPlan('))]
wire_start = html.index('        const imgF = scope?.ownOnly')
wire = html[wire_start:html.index('        const audF =', wire_start)]
scene_start = html.index('          cards.forEach((c, i) => {', html.index("fd.append('scenes', JSON.stringify(sceneList()"))
scene_wire = html[scene_start:html.index('          let start =', scene_start)]
png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7e0AAAAASUVORK5CYII='

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content('''<div id="studio"><div id="global"><label class="ref filled"></label></div>
      <div class="sc"><textarea></textarea><div class="local"></div></div>
      <div class="sc"><textarea>@Global</textarea><div class="local"></div></div></div>''')
    page.add_script_tag(content=f"const imageURL = 'data:image/png;base64,{png}';")
    page.add_script_tag(content='''
      const $ = (s, r = document) => r.querySelector(s);
      const $$ = (s, r = document) => [...r.querySelectorAll(s)];
      const esc = s => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;');
      const root = $('#studio'), imgsEl = $('#global'), vidsEl = null;
      const cfg = {mode:'long', scenes:true, maxImages:9};
      let activePart = 0;
      root._mode = 'parts'; root._next = () => activePart;
      const pngFile = name => new File(['png-test'], name, {type:'image/png'});
      const definitions = ['Global', 'LocalA', 'LocalB'].map(name => ({id:name, name, type:'person', what:name + ' description', features:name + ' clothes', voice:null,
        images:[{on:true, file:name+'.png', url:imageURL}]}));
      const RMODE = {cards:definitions, loaded:true, types:{person:'Person'}, get:id => RMODE.cards.find(c=>c.id===id), key:c=>JSON.stringify(c), tok:name=>name,
        mentioned:(card,text)=>text.includes('@'+card.name), plain:(card,text)=>text.replaceAll('@'+card.name, card.name), onChange:()=>{}};
      const RMB = {sel:new Set(['Global'])};
      const rmRef = false, rmVoice = true, sceneRefs = true;
      const ownAud = () => 0, trackGen = () => false;
      const files = selector => selector.includes('sv-') ? [{_file:pngFile('global-camera-or-audio')}] : [];
      const tagged = card => $('textarea',card).value;
      const promptEl = () => $('textarea');
      const rmUsed = () => [{card:definitions[0], ent:{ok:true, imgs:[pngFile('Global.png')], voice:null}}];
      $('#global label')._file = pngFile('global-manual.png');
      const goTo = () => {};
    ''' + picker + simple + scope_functions)
    page.evaluate('''() => {
      $$('.sc',root).forEach(c => {
        c._files = []; c._sceneRm = rmSimple($('.local',c), {ephemeral:true,key:'scene',tags:true,
          field:()=>$('textarea',c), own:()=>c._files.length, max:9, hint:'Scene only'});
      });
      $$('.sc',root)[0]._files = [pngFile('scene-manual.png')];
    }''')
    first = page.locator('.sc').nth(0)
    first.locator('.rmb-add').click()
    page.locator('#rmPickM [data-id="LocalA"] .rmb-pick').click()
    page.locator('#rmPickM [data-id="LocalB"] .rmb-pick').click()
    page.locator('#rmPickM [data-x]').click()
    first.locator('textarea').fill('@LocalA talks to @LocalB. <Picture 1> is the location.')
    page.wait_for_function("$$('.sc',root)[0]._sceneRm.files().length === 2")
    assert page.evaluate('rmCheck()') == ''
    result = page.evaluate('''() => {
      const c = $$('.sc',root)[0], scope = rmSceneScope();
      return {own:scope.ownOnly, common:scope.plan.length, files:sceneReferenceFiles(c).map(f=>f.name), prompt:c._sceneRm.apply(tagged(c))};
    }''')
    assert result['own'] and result['common'] == 0
    assert result['files'] == ['scene-manual.png', 'LocalA.png', 'LocalB.png']
    assert '<Picture 2>' in result['prompt'] and '<Picture 3>' in result['prompt']
    assert 'Global' not in result['prompt']
    assert page.evaluate("$$('.sc',root)[1]._sceneRm.cards().length") == 0
    # Actual multipart construction must exclude common photos, camera and audio references.
    actual = page.evaluate('''sources => {
      const fd = new FormData(), scope = rmSceneScope(), plan = scope.plan;
      const cards = $$('.sc',root), index = 0, continuationFrame = null, continuationRefs = [];
      eval(sources[0]); eval(sources[1]);
      return [...fd.entries()].map(([key,file])=>[key,file.name]);
    }''', [wire, scene_wire])
    assert actual == [['simg0_0', 'scene-manual.png'], ['simg0_1', 'LocalA.png'], ['simg0_2', 'LocalB.png']], actual
    # Global reference inheritance still works in a scene with no private attachments.
    assert page.evaluate('''() => {activePart=1;const s=rmSceneScope();return !s.ownOnly && s.plan[0].card.id==='Global';}''')
    page.evaluate('activePart=0')
    first.locator('textarea').fill('@Global stands here.')
    assert 'Global' in page.evaluate('rmCheck()')
    first.locator('textarea').fill('@LocalA stands beside <Picture 9>.')
    assert '<Picture 9>' in page.evaluate('rmCheck()')
    first.locator('textarea').fill('@LocalA talks to @LocalB.')
    # Persist selection state, then portable files independently of the global card library.
    restored = page.evaluate('''async () => {
      const c = $$('.sc',root)[0], state = JSON.parse(JSON.stringify(c._sceneRm.state()));
      c._sceneRm.restoreState(state);
      const rows = await c._sceneRm.snapshot();
      const meta = {}, entries = []; await packSceneReferenceCards(meta,entries,c,0);
      const archive = Object.fromEntries(entries.map(x=>[x.name,x.blob]));
      RMODE.cards = [];
      const host=document.createElement('div');document.body.append(host);
      const copy={_files:[],_sceneRm:rmSimple(host,{ephemeral:true,key:'copy',tags:true,field:()=>$('textarea',c),own:()=>0,max:9,hint:''})};
      unpackSceneReferenceCards(meta,archive,copy,0);
      await copy._sceneRm.snapshot();
      return {cards:copy._sceneRm.cards().map(x=>x.name),files:sceneReferenceFiles(copy).map(f=>f.name),rows:rows.length};
    }''')
    assert restored == {'cards': ['LocalA', 'LocalB'], 'files': ['LocalA.png', 'LocalB.png'], 'rows': 2}, restored
    assert not errors, errors
    browser.close()
print('PASS: per-scene card picker; 2 characters + manual image; isolated multipart files; independent scenes; global inheritance; missing-card/image guards; portable archive round trip.')
