from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ui = Path(__file__).parents[1] / 'ui'
projects = {
    'intro': {'run':'intro','t':1797930000000,'studioProject':{'id':'intro','name':'Заставка к фильму','folder':'Заставка к фильму'},'workspace':'long','scenes':[{'prompt':'Первый кадр','sec':10},{'prompt':'Второй кадр','sec':10}], 'story':{'all':'Сюжет заставки'},'mode':'parts','snd':'none'},
    'ad': {'run':'ad','t':1797830000000,'studioProject':{'id':'ad','name':'Рекламный клип','folder':'Реклама'},'workspace':'long','scenes':[{'prompt':'Реклама','sec':10}], 'story':{'all':'Сюжет рекламы'},'mode':'parts','snd':'none'}
}

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1600,'height':900})
    page.set_default_timeout(8000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(e.stack))
    def route(r):
        url=r.request.url
        if url.endswith('/ui/accelerated.js'):
            r.fulfill(body=(ui/'accelerated.js').read_text(encoding='utf-8'),content_type='text/javascript')
        elif '/api/long/project' in url:
            if r.request.method=='POST':
                body=r.request.post_data_json
                if body['project'].get('studioProject'):
                    projects[body['run']]=body['project']
                r.fulfill(json={'ok':True})
            elif 'list=1&workspace=' in url:
                mode=url.split('workspace=')[-1]
                r.fulfill(json=[{'run':k,'t':v['t'],'scenes':len(v['scenes']),'studioProject':v['studioProject']} for k,v in projects.items() if v.get('workspace')==mode])
            elif 'run=' in url:
                run=url.split('run=')[-1]
                r.fulfill(json={'project':projects[run],'refs':[]} if run in projects else {})
            else: r.fulfill(json={})
        elif '/api/' in url:
            if any(x in url for x in ['/api/library','/api/refmodes','/api/results/projects','/api/reflab/runs']): r.fulfill(json=[])
            elif '/api/status' in url: r.fulfill(json={'online':False,'engine':'external','models':[],'modes':[],'setup_done':True,'configured':True})
            elif '/api/llmapi' in url: r.fulfill(json={'services':{'openrouter':{'title':'Test','keyurl':'','model':''}},'profiles':[]})
            elif '/api/reflab/presets' in url: r.fulfill(json={'types':{},'presets':{'character':{},'object':{},'location':{}},'mine':[]})
            else: r.fulfill(json={})
        elif '/ui/' in url: r.fulfill(status=404,body='')
        else: r.fulfill(body=(ui/'index.html').read_text(encoding='utf-8'),content_type='text/html')
    page.route('**/*',route)
    page.goto('http://studio-organizer.test/',wait_until='domcontentloaded')
    page.wait_for_function("document.querySelector('#view-long')._restoring === false")
    page.evaluate("goTo('long')")
    home=page.locator('#view-long .studio-home')
    expect(home.locator('.organizer-card')).to_have_count(2)
    expect(home.get_by_text('Мои проекты',exact=True)).to_be_visible()
    for mode in ('rhlong','clip','rhclip','actionsc','rhactionsc','video','lipsync','refs','rhrefs','actor','swap','action','rhaction','krea','imgedit','accelerated'):
        assert page.locator('#view-'+mode+' .studio-organizer').count()==1,mode
    assert page.locator('#view-rhlong .organizer-card').count()==0
    assert page.locator('#view-clip .organizer-card').count()==0
    intro=home.locator('.organizer-card').filter(has_text='Заставка к фильму')
    expect(intro).to_contain_text('Сцен: 2')
    home.locator('.organizer-search').fill('рекламный')
    expect(home.locator('.organizer-card')).to_have_count(1)
    home.locator('.organizer-search').fill('')
    intro.locator('summary').click()
    intro.get_by_role('button',name='В архив').click()
    expect(home.locator('.organizer-card')).to_have_count(1)
    home.get_by_role('button',name='Архив (1)').click()
    expect(intro).to_be_visible()
    intro.locator('summary').click()
    intro.get_by_role('button',name='Переименовать карточку').click()
    page.locator('dialog.studio-title-dialog input[name=name]').fill('Новая заставка')
    page.locator('dialog.studio-title-dialog button[value=save]').click()
    expect(home.get_by_text('Новая заставка',exact=True)).to_be_visible()
    page.reload(wait_until='domcontentloaded')
    page.wait_for_function("document.querySelector('#view-long')._restoring === false")
    page.evaluate("goTo('long')")
    home.get_by_role('button',name='Архив (1)').click()
    intro=home.locator('.organizer-card').filter(has_text='Новая заставка')
    expect(intro).to_be_visible()
    intro.locator('summary').click()
    intro.get_by_role('button',name='Вернуть в работу').click()
    home.get_by_role('button',name='В работе (2)').click()
    intro.get_by_role('button',name='Открыть').click()
    expect(page.locator('#view-long .studio-project-name')).to_have_text('Заставка к фильму')
    expect(page.locator('#view-long .st-all')).to_have_value('Сюжет заставки')
    expect(page.locator('#view-long .sc textarea').first).to_have_value('Первый кадр')
    page.locator('#view-long .st-all').fill('Изменённый сюжет заставки')
    page.locator('#view-long .studio-projects-back').click()
    home.locator('.organizer-card').filter(has_text='Рекламный клип').get_by_role('button',name='Открыть').click()
    expect(page.locator('#view-long .studio-project-name')).to_have_text('Рекламный клип')
    expect(page.locator('#view-long .st-all')).to_have_value('Сюжет рекламы')
    page.locator('#view-long .studio-projects-back').click()
    home.locator('.organizer-card').filter(has_text='Новая заставка').get_by_role('button',name='Открыть').click()
    expect(page.locator('#view-long .st-all')).to_have_value('Изменённый сюжет заставки')
    expect(page.locator('#view-long .sc textarea').first).to_have_value('Первый кадр')
    page.locator('#view-long .studio-projects-back').click()
    ad=home.locator('.organizer-card').filter(has_text='Рекламный клип')
    ad.locator('summary').click()
    assert ad.get_by_role('button',name='Удалить проект',exact=True).count()==1
    assert ad.get_by_role('button',name='Удалить из архива').count()==0
    ad.get_by_role('button',name='В архив').click()
    home.get_by_role('button',name='Архив (1)').click()
    ad.locator('summary').click()
    ad.get_by_role('button',name='Удалить из архива').click()
    page.locator('.modal').filter(has_text='Убрать проект').get_by_role('button',name='Отмена').click()
    expect(ad).to_be_visible()
    ad.locator('summary').click()
    ad.get_by_role('button',name='Удалить из архива').click()
    page.locator('.modal').filter(has_text='Убрать проект').get_by_role('button',name='Удалить из архива').click()
    expect(home.get_by_role('button',name='Архив (0)')).to_be_visible()
    expect(ad).to_have_count(0)
    assert 'ad' in projects
    page.reload(wait_until='domcontentloaded')
    page.wait_for_function("document.querySelector('#view-long')._restoring === false")
    page.evaluate("goTo('long')")
    expect(home.get_by_role('button',name='В работе (1)')).to_be_visible()
    expect(home.get_by_role('button',name='Архив (0)')).to_be_visible()
    assert home.get_by_text('Рекламный клип',exact=True).count()==0
    page.evaluate("async()=>{await rememberRecentProject('long',new File(['fake'],'Рекламный клип.h3studio'),null,'ad');await document.querySelector('#view-long')._refreshOrganizedHome();}")
    expect(home.get_by_role('button',name='В работе (2)')).to_be_visible()
    expect(home.get_by_text('Рекламный клип',exact=True)).to_be_visible()
    # Direct removal from the active list, without an intermediate archive entry.
    ad=home.locator('.organizer-card').filter(has_text='Рекламный клип')
    ad.locator('summary').click()
    ad.get_by_role('button',name='Удалить проект',exact=True).click()
    question=page.locator('.modal').filter(has_text='Убрать проект')
    expect(question).to_contain_text('Файлы на диске')
    question.get_by_role('button',name='Отмена').click()
    expect(ad).to_be_visible()
    ad.locator('summary').click()
    ad.get_by_role('button',name='Удалить проект',exact=True).click()
    question.get_by_role('button',name='Удалить проект',exact=True).click()
    expect(home.get_by_role('button',name='В работе (1)')).to_be_visible()
    expect(home.get_by_role('button',name='Архив (0)')).to_be_visible()
    assert 'ad' in projects
    page.reload(wait_until='domcontentloaded')
    page.wait_for_function("document.querySelector('#view-long')._restoring === false")
    page.evaluate("goTo('long')")
    expect(home.get_by_role('button',name='В работе (1)')).to_be_visible()
    expect(home.get_by_role('button',name='Архив (0)')).to_be_visible()

    # A named simple video project is retained without exporting a duplicate zip.
    page.wait_for_function('MEM.ready')
    page.evaluate("goTo('video')")
    root=page.locator('#view-video')
    page.evaluate("setVideoProject($('#view-video'),{id:'vid1',name:'Video one',folder:'Video one'});$('#view-video')._showStudioEditor();$('#vPrompt').value='Video prompt one'")
    root.locator('.studio-projects-back').click()
    expect(root.locator('.organizer-card').filter(has_text='Video one')).to_be_visible()
    page.evaluate("setVideoProject($('#view-video'),{id:'vid2',name:'Video two',folder:'Video two'});$('#view-video')._showStudioEditor();$('#vPrompt').value='Video prompt two'")
    root.locator('.studio-projects-back').click()
    expect(root.locator('.organizer-card')).to_have_count(2)
    root.locator('.organizer-card').filter(has_text='Video one').get_by_role('button',name='Открыть').click()
    expect(page.locator('#vPrompt')).to_have_value('Video prompt one')
    root.locator('.studio-projects-back').click()
    root.locator('.organizer-card').filter(has_text='Video two').get_by_role('button',name='Открыть').click()
    expect(page.locator('#vPrompt')).to_have_value('Video prompt two')
    # Shared image project (T2I and editing) keeps both prompts with one card.
    page.evaluate("goTo('krea')")
    img=page.locator('#view-krea')
    page.evaluate("imageProject={id:'im1',name:'Image one',folder:'Image one'};for (const v of ['krea','imgedit','qwen','inpaint'])$('#view-'+v)._studioProject=imageProject;$('#view-krea')._showStudioEditor();$('.kr-prompt').value='Image one prompt';$('.qw-prompt').value='Edit one prompt'")
    img.locator('.studio-projects-back').click()
    expect(img.locator('.organizer-card').filter(has_text='Image one')).to_be_visible()
    page.evaluate("imageProject={id:'im2',name:'Image two',folder:'Image two'};for (const v of ['krea','imgedit','qwen','inpaint'])$('#view-'+v)._studioProject=imageProject;$('#view-krea')._showStudioEditor();$('.kr-prompt').value='Image two prompt';$('.qw-prompt').value='Edit two prompt'")
    img.locator('.studio-projects-back').click()
    expect(img.locator('.organizer-card')).to_have_count(2)
    img.locator('.organizer-card').filter(has_text='Image one').get_by_role('button',name='Открыть').click()
    expect(img.locator('.kr-prompt')).to_have_value('Image one prompt')
    assert page.locator('.qw-prompt').input_value()=='Edit one prompt'
    img.locator('.studio-projects-back').click()
    target=img.locator('.organizer-card').filter(has_text='Image two')
    target.locator('summary').click()
    target.get_by_role('button',name='Удалить проект',exact=True).click()
    page.locator('.modal').filter(has_text='Убрать проект').get_by_role('button',name='Удалить проект',exact=True).click()
    expect(img.get_by_role('button',name='В работе (1)')).to_be_visible()
    expect(img.get_by_role('button',name='Архив (0)')).to_be_visible()
    assert page.evaluate("async()=>!!await memFile('get','h3-organized-drafts/images/im2')")

    # Clip local and runninghub projects use independent disk lists and metadata.
    for mode in ('clip','rhclip','actionsc','rhactionsc','rhlong'):
        page.wait_for_function("mode=>$('#view-'+mode)._restoring===false",arg=mode)
        page.evaluate("mode=>{goTo(mode);if(!$('#view-'+mode).classList.contains('active'))$$('.view').forEach(v=>v.classList.toggle('active',v.id==='view-'+mode));}",mode)
        root=page.locator('#view-'+mode)
        for n in (1,2):
            page.evaluate("""([mode,n])=>{const root=$('#view-'+mode);root._run=mode+n;setVideoProject(root,{id:mode+n,name:mode+' '+n,folder:mode+n});root._showStudioEditor();$('.sc textarea',root).value=mode+' scene '+n;const c=$('.clip-all',root)||$('.st-all',root);if(c)c.value=mode+' story '+n;}""",[mode,n])
            root.locator('.studio-projects-back').evaluate('el=>el.click()')
            expect(root.locator('.organizer-card')).to_have_count(n)
        root.locator('.organizer-card').filter(has_text=mode+' 1').get_by_role('button',name='Открыть').evaluate('el=>el.click()')
        expect(root.locator('.sc textarea').first).to_have_value(mode+' scene 1')
        if mode in ('clip','rhclip','rhlong'):
            expect(root.locator('.clip-all,.st-all')).to_have_value(mode+' story 1')
    # Accelerated generation reuses its existing WIP snapshots; no new ZIP.
    page.evaluate("goTo('accelerated')")
    ac=page.locator('#view-accelerated')
    page.wait_for_function("async()=>!!await WIP.get('accelerated/active')")
    for n in (1,2):
        page.evaluate("n=>{const r=$('#view-accelerated');r._studioProject={id:'ac'+n,name:'Accel '+n,folder:'Accel '+n};r._showStudioEditor();$('#acPrompt').value='accelerated '+n;$('#acPrompt').dispatchEvent(new Event('input'));}",n)
        ac.locator('.studio-projects-back').evaluate('el=>el.click()')
        expect(ac.locator('.organizer-card')).to_have_count(n)
    ac.locator('.organizer-card').filter(has_text='Accel 1').get_by_role('button',name='Открыть').evaluate('el=>el.click()')
    expect(page.locator('#acPrompt')).to_have_value('accelerated 1')
    assert not errors,errors
    browser.close()
print('PASS: local Studio project cards, search, archive, restore, persistent card renaming, one-scene project, project switching and story preservation; shared organizer, isolated sections, and simple video draft switching.')
