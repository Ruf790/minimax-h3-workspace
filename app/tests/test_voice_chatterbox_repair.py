"""Voice Lab classic Chatterbox checkpoint integrity and repair, using fake files/network."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0,str(Path(__file__).parents[1]))
import voicelab
from server import App

def weights():
    h=json.dumps({"tensor":{"dtype":"U8","shape":[4],"data_offsets":[0,4]}}).encode()
    return len(h).to_bytes(8,'little')+h+b'abcd'

def make_pack(d, omit=()):
    d.mkdir(parents=True,exist_ok=True)
    for name in voicelab.VC_REQUIRED_FILES:
        if name not in omit:
            (d/name).write_bytes(weights() if name.endswith('.safetensors') else b'{"tokenizer":{}}')

class FakeResponse:
    def __init__(self,data,status=200,headers=None):
        self.data=data
        self.status=status
        self.headers=headers or {}
        self.content=self
    async def __aenter__(self):return self
    async def __aexit__(self,*args):pass
    async def json(self,**kwargs):return self.data
    async def iter_chunked(self,n):yield self.data

class TestChatterboxRepair(unittest.IsolatedAsyncioTestCase):
    def test_missing_corrupt_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'chatterbox'
            make_pack(d,('ve.safetensors','s3gen.safetensors'))
            self.assertEqual(voicelab.vc_pack_status(d)['missing'],['ve.safetensors','s3gen.safetensors'])
            (d/'ve.safetensors').write_bytes(weights()[:-1])
            self.assertFalse(voicelab.vc_file_valid(d/'ve.safetensors'))
            make_pack(d)
            self.assertEqual(voicelab.vc_pack_status(d)['missing'],[])
    async def test_repair_shared_and_download_only_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)/'tts'/'chatterbox'
            d=base/'chatterbox'
            make_pack(d,('ve.safetensors','s3gen.safetensors'))
            shared=base/'_shared'
            shared.mkdir()
            (shared/'ve.safetensors').write_bytes(weights())
            # Resume an existing repair download.
            content=weights()
            (d/'s3gen.safetensors.h3repair.part').write_bytes(content[:9])
            before={name:(d/name).stat().st_mtime_ns for name in ('t3_cfg.safetensors','tokenizer.json')}
            requests=[]
            def get(url,**kwargs):
                requests.append((url,kwargs))
                if '/api/models/' in url:
                    return FakeResponse([{'path':n,'type':'file','size':len(content)} for n in voicelab.VC_REQUIRED_FILES])
                assert url.endswith('/s3gen.safetensors'),url
                assert kwargs['headers']=={'Range':'bytes=9-'}
                return FakeResponse(content[9:],206,{'Content-Range':f'bytes 9-{len(content)-1}/{len(content)}'})
            state=SimpleNamespace(voice_vc_info=AsyncMock(return_value={}),voice_vc_pack_dir=AsyncMock(return_value=d),session=SimpleNamespace(get=get))
            with patch('server.engine.mirrored',side_effect=lambda x:x),patch('server.engine.system_proxy',return_value=None):
                result=await App.h_voice_vc_repair(state,None)
            self.assertEqual(result.status,200,result.text)
            j=json.loads(result.text)
            self.assertEqual(j['restored'],['ve.safetensors'])
            self.assertEqual(j['downloaded'],['s3gen.safetensors'])
            self.assertEqual(voicelab.vc_pack_status(d)['missing'],[])
            self.assertEqual(len(requests),2)
            self.assertEqual(before,{name:(d/name).stat().st_mtime_ns for name in before})
            self.assertIsNone(state.vc_repair_dl)
            # Complete pack triggers no downloads even on repeated clicks.
            with patch('server.engine.mirrored',side_effect=lambda x:x),patch('server.engine.system_proxy',return_value=None):
                again=await App.h_voice_vc_repair(state,None)
            self.assertEqual(again.status,200)
            self.assertEqual(len(requests),2)
    async def test_repair_refuses_changed_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'chatterbox'
            state=SimpleNamespace(voice_vc_info=AsyncMock(return_value={}),voice_vc_pack_dir=AsyncMock(return_value=d))
            req=SimpleNamespace(json=AsyncMock(return_value={'path':str(d.parent/'other')}))
            result=await App.h_voice_vc_repair(state,req)
            self.assertEqual(result.status,409)
            self.assertFalse(d.exists())
    async def test_remote_never_resolved(self):
        state=SimpleNamespace(rh=lambda:False,comfy='http://remote.example:8188')
        self.assertIsNone(await App.voice_vc_pack_dir(state,{'input':{}}))
    async def test_classic_root_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)/'models'/'tts'/'chatterbox'
            legacy=base/'resembleai_default_voice'
            make_pack(legacy)
            state=SimpleNamespace(rh=lambda:False,comfy='http://127.0.0.1:8188',comfy_json=AsyncMock(return_value=(200,{'models_root':str(base),'models':[]})))
            self.assertEqual(await App.voice_vc_pack_dir(state,{'input':{}}),legacy)

if __name__=='__main__':
    unittest.main()
