"""Fresh isolated model directory fixtures, actual mode detection, no GPU or downloads."""
import sys,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
sys.path.insert(0,str(Path(__file__).parents[1]))
import catalog,server
from aiohttp import web
class RefDependencies(unittest.IsolatedAsyncioTestCase):
 async def test_clean_profile_partial_then_ready(self):
  for engine in ('external','managed'):
   with self.subTest(engine=engine),tempfile.TemporaryDirectory(prefix='Workspace fixture ') as tmp:
    folder=Path(tmp)/'models';folder.mkdir()
    s=server.App.__new__(server.App);s.config={'engine':engine,'modes':['video']};s.comfy_override='http://127.0.0.1:8188';s.model_names={}
    s.model_download_root=AsyncMock(return_value=folder)
    cats={v['category'] for variants in catalog.VARIANTS.values() for v in variants.values()}
    for c in cats:(folder/c).mkdir()
    unavailable=set()
    async def api(method,path,**kw):
     if path=='/experiment/models':return 200,[{'name':c,'folders':[str(folder/c)]} for c in cats]
     c=path.rsplit('/',1)[-1]
     if c in unavailable:return 503,{}
     return 200,[str(p.relative_to(folder/c)) for p in (folder/c).rglob('*.safetensors')]
    s.comfy_json=api
    required=[catalog.model_entry(r,s.choice()[r]) for r in catalog.MODE_ROLES['refs']]
    # Other category holds a same-name file: it is not registered for the expected loader.
    mistaken=required[-1];wrong=folder/('vae' if mistaken['category']!='vae' else 'loras')/mistaken['file'];wrong.write_bytes(b'test')
    for e in required[:-1]:
     f=folder/e['category']/Path(e['name'].replace(chr(92),'/'));f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'fixture')
    with self.assertRaises(web.HTTPBadRequest) as cm:await s.need_models('refs')
    self.assertIn(mistaken['file'],cm.exception.text);self.assertNotIn('не установлен',cm.exception.text)
    manifest=json.loads((await s.h_model_location(SimpleNamespace(json=AsyncMock(return_value={'mode':'refs'})))).text)
    self.assertEqual([f['role'] for f in manifest['files'] if not f['have'] and not f['optional']],[mistaken['role']]);self.assertEqual(Path(manifest['folder']),folder)
    unavailable.add(mistaken['category'])
    with self.assertRaises(web.HTTPServiceUnavailable):await s.need_models('refs')
    unavailable.clear();correct=folder/mistaken['category']/Path(mistaken['name'].replace(chr(92),'/'));correct.parent.mkdir(parents=True,exist_ok=True);correct.write_bytes(b'fixture')
    await s.need_models('refs');self.assertIn('refs',s.modes());self.assertEqual(s.config['modes'],['video']);self.assertTrue(wrong.exists())
    manifest=json.loads((await s.h_model_location(SimpleNamespace(json=AsyncMock(return_value={'mode':'refs'})))).text)
    self.assertTrue(all(f['have'] and Path(f['path']).is_file() for f in manifest['files'] if not f['optional']))
 async def test_runninghub_unchanged(self):
  s=server.App.__new__(server.App);s.config={'engine':'cloud','modes':['video']};s.model_names={'existing':'x'};s.rh=lambda:True;s.resolve_models=AsyncMock()
  await s.need_models('refs');s.resolve_models.assert_not_awaited()
if __name__=='__main__':unittest.main()
