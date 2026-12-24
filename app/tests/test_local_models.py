"""Isolated regression test. No live ComfyUI, installed weights, or user config needed."""
import asyncio
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
import localmodels as lm


def weights(file, key='weight', size=256):
    file.parent.mkdir(parents=True, exist_ok=True)
    header = json.dumps({key:dict(dtype="U8", shape=[size], data_offsets=[0,size])}).encode()
    header += b' ' * (-len(header) % 8)
    file.write_bytes(len(header).to_bytes(8,'little') + header + bytes(size))


def test_local_models():
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as worker:
        base = Path(tmp)/'models'
        base.mkdir()
        source = Path(tmp)/'Тестовая папка'
        sheet = source/'Audio'/lm.sheetsage.MODEL_FILE
        weights(sheet)
        app = server.App.__new__(server.App)
        app.config = {}
        app.comfy_override = 'http://localhost:8188'
        app.comfy_dirs = AsyncMock(return_value=(base,None))
        app.voice_models_dir = AsyncMock(return_value=base/'omnivoice')
        async def fake(method, path, **kwargs):
            if path=='/experiment/models':
                return 200, []
            folder = base/path.split('/')[-1]
            return 200, [str(f.relative_to(folder)) for f in folder.rglob('*.safetensors')]
        app.comfy_json = fake

        def api(**data):
            req = SimpleNamespace(content_type='application/json',headers={'X-Workspace':'local-models'},json=AsyncMock(return_value=data))
            res = worker.submit(lambda:asyncio.run(app.h_local_models(req))).result()
            return res.status,json.loads(res.body)

        groups = dict(triposplat=5,trellis=4,texture=7,icons=6,sheet=1,omni=2,v2p=2,lora=3,catalog=sum(len(v) for v in lm.catalog.VARIANTS.values()))
        for group, count in groups.items():
            status, data=api(action='list',group=group)
            assert status==200 and len(data['rows'])==count, (group,data)
            assert all(r.get('folder') for r in data['rows'])
        app.comfy_override='https://example.invalid'
        assert api(action='list',group='sheet')[1]['warning']
        app.comfy_override='http://localhost:8188'
        row=lm.entries(app,server.ROOT,'sheet')[0]
        assert api(action='link',group='sheet',id=row['id'],path=str(sheet),folder=str(source))[0]==400
        assert not list(base.iterdir())
        broken=source/'bad'/sheet.name
        broken.parent.mkdir()
        broken.write_bytes(b'not weights')
        assert api(action='check',group='sheet',id=row['id'],path=str(broken))[0]==400
        lora=source/'example.safetensors'
        weights(lora,'example.lora_down.weight')
        assert len(api(action='scan',group='lora',path=str(source))[1]['hits'])==1
        omni=source/'OmniVoice'
        weights(omni/'model.safetensors')
        (omni/'config.json').write_text('{"model_type":"omnivoice"}')
        assert not api(action='scan',group='omni',path=str(source))[1]['hits']
        weights(omni/'audio_tokenizer/model.safetensors')
        (omni/'not_a_model.py').write_text('ignored')
        item=api(action='scan',group='omni',path=str(source))[1]['hits'][0]
        assert api(action='link',group='omni',folder=str(base/'omnivoice'),**item)[0]==200
        dest=base/'omnivoice'/omni.name
        assert (dest/'model.safetensors').samefile(omni/'model.safetensors')
        assert not (dest/'not_a_model.py').exists()

        with sync_playwright() as pw:
            b=pw.chromium.launch()
            page=b.new_page(viewport={'width':1220,'height':780})
            page.set_default_timeout(4000)
            errors=[]
            page.on('pageerror',lambda exc: errors.append(str(exc)))
            def route(r):
                path=r.request.url.split('localhost',1)[-1]
                if path=='/':
                    html=(server.ROOT/'ui/index.html').read_text(encoding='utf8')
                    fragment=html[html.index('<dialog id="localModels"'):]
                    return r.fulfill(content_type='text/html; charset=utf-8',
                        body='<div class="view"><button data-local-models="td">3D</button></div>'+fragment)
                if path=='/api/models/local':
                    status,data=api(**r.request.post_data_json)
                    return r.fulfill(status=status,json=data)
                return r.fulfill(status=404,json={})
            page.route('**/*',route)
            page.goto('http://localhost/',wait_until='domcontentloaded')
            page.evaluate('(paths)=>window.pywebview={api:{pick_folder:async()=>paths[0],pick_model_file:async()=>paths[1]}}',[str(source),str(sheet)])
            page.locator('[data-local-models="td"]').first.evaluate('e=>e.click()')
            dlg=page.locator('#localModels')
            expect(dlg).to_be_visible()
            for group,count in groups.items():
                dlg.locator('select').select_option(group)
                expect(dlg.locator('article')).to_have_count(count)
            dlg.locator('select').select_option('sheet')
            dlg.locator('[data-scan]').click()
            expect(dlg.locator('article')).to_contain_text(str(sheet))
            dlg.get_by_text('Выбрать файл',exact=True).click()
            dlg.get_by_text('Подключить',exact=True).click()
            target=base/'audio_encoders'/'Workspace'/sheet.name
            expect(dlg.locator('.lm-found')).to_contain_text(str(target))
            dlg.locator('[data-close]').click()
            assert sheet.samefile(target)
            assert not errors,errors
            b.close()
        weights(broken)
        assert api(action='link',group='sheet',id=row['id'],path=str(broken),folder=str(base/'audio_encoders'))[0]==400
        assert target.samefile(sheet) and not app.config
        print('Local model tests passed.')


if __name__=='__main__':
    test_local_models()

