"""Server preflight and public URL checks, no live writes or network."""
import sys,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
sys.path.insert(0,str(Path(__file__).parents[1]))
import catalog,server
from aiohttp import web
class ModelPaths(unittest.IsolatedAsyncioTestCase):
 async def test_all_mode_dependencies_and_registered_file(self):
  with tempfile.TemporaryDirectory() as temp:
   folder=Path(temp)/'models';folder.mkdir();extra=Path(temp)/'other';extra.mkdir()
   model=catalog.model_entry('qwen_unet',catalog.DEFAULT_CHOICE['qwen_unet']);actual=extra/model['file'];actual.touch()
   state=server.App.__new__(server.App);state.config={'engine':'external'};state.comfy_override='http://127.0.0.1:8188';state.model_download_root=AsyncMock(return_value=folder)
   async def resolve():
    state.model_names={r:catalog.model_entry(r,v)['name'] for r,v in catalog.DEFAULT_CHOICE.items()};state.model_names['qwen_unet']=actual.name;state.model_found={'qwen_unet'};state.model_checked={'diffusion_models','vae','text_encoders','loras'}
   state.resolve_models=resolve;state.comfy_json=AsyncMock(return_value=(200,[{'name':'diffusion_models','folders':[str(extra)]}]))
   req=SimpleNamespace(json=AsyncMock(return_value={'mode':'qwen'}));j=json.loads((await state.h_model_location(req)).text)
   self.assertEqual({f['role'] for f in j['files']},set(catalog.MODE_ROLES['qwen']+catalog.MODE_OPTIONAL['qwen']))
   f=next(f for f in j['files'] if f['role']=='qwen_unet');self.assertEqual(f['path'],str(actual));self.assertTrue(f['have']);self.assertIn('/blob/',f['page'])
   with patch.object(server.subprocess,'Popen') as launched:
    req=SimpleNamespace(json=AsyncMock(return_value={'role':'qwen_unet','open':True}));await state.h_model_location(req);launched.assert_called_once_with(['explorer',str(extra)])
   with patch.object(server.webbrowser,'open',return_value=True) as opened:
    await state.h_models_open(SimpleNamespace(json=AsyncMock(return_value={'role':'qwen_unet'})));self.assertIn('/blob/',opened.call_args.args[0])
   with patch.object(server.webbrowser,'open',return_value=False):
    with self.assertRaises(web.HTTPServiceUnavailable):await state.h_models_open(SimpleNamespace(json=AsyncMock(return_value={'role':'qwen_unet'})))
   with self.assertRaises(web.HTTPBadRequest):await state.h_models_download(SimpleNamespace(json=AsyncMock(return_value={'folder':str(folder),'confirmed_folder':'wrong','roles':['qwen_unet']})))
 async def test_prepare_folder_does_not_fall_back_to_other_drive(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);real=root/'real';bad=root/'bad';real.mkdir();bad.mkdir()
   state=server.App.__new__(server.App);state.config={'engine':'external'};state.comfy_override='http://127.0.0.1:8188';state.comfy_dirs=AsyncMock(return_value=(real,real))
   result=await state.h_prepare_location(SimpleNamespace(json=AsyncMock(return_value={'dir':str(bad)})));j=json.loads(result.text);self.assertEqual(j,{'models':'','nodes':''})
if __name__=='__main__':unittest.main()
