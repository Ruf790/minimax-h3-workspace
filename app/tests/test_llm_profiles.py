"""Model discovery does not issue completions or expose credentials."""
import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock
sys.path.insert(0,str(Path(__file__).parents[1]))
import llmapi
from server import App

class Profiles(unittest.TestCase):
    def setUp(self):
        self.old={"id":"old","svc":"other","name":"cx/gpt","model":"cx/gpt","url":"https://anymodel.org/v1","key":"test:fake"}
        self.cfg={"llm_api":{**self.old,"on":True},"llm_profiles":[self.old]}
        self.enc=patch.object(llmapi,'protect',lambda s:'test:'+s)
        self.dec=patch.object(llmapi,'unprotect',lambda s:s.removeprefix('test:') if s else '')
        self.enc.start();self.dec.start()
        self.addCleanup(self.enc.stop);self.addCleanup(self.dec.stop)

    def test_migrate_and_switch_preserves_key(self):
        p=llmapi.profiles(self.cfg)[0]
        self.assertEqual((p["id"],p["svc"],p["name"],p["key"]),("old","anymodel","AnyModel","test:fake"))
        current,got=llmapi.change(self.cfg,{"id":"old","select_model":"cx/new"},"unused")
        self.assertEqual(current["model"],"cx/new")
        self.assertEqual(current["key"],"test:fake")
        self.assertTrue(current["on"])
        self.assertEqual(got[0]["name"],"AnyModel")
        self.assertEqual(self.old["svc"],"other")
        self.assertEqual(llmapi.prepare({"messages":[]},llmapi.settings(current))[0],"https://anymodel.org/v1/chat/completions")

    def test_discovery_and_endpoint_isolation(self):
        old=llmapi.profiles(self.cfg)[0]
        url,headers=llmapi.catalog_request(old,{"id":"old","svc":"anymodel","url":"https://anymodel.org/v1"})
        self.assertEqual(url,"https://anymodel.org/v1/models")
        self.assertEqual(headers["Authorization"],"Bearer fake")
        for body in ({"svc":"tokenator","url":"https://api.tokenator.top/v1"},{"svc":"other","url":"https://unrelated.example/v1"},{"svc":"other","url":""}):
            with self.assertRaises(ValueError):llmapi.catalog_request(old,body)
        with self.assertRaises(ValueError):llmapi.catalog_request(None,{"svc":"other","url":"http://unsafe.example/v1","key":"new"})

    def test_tokenator_domains_and_new_profiles(self):
        for domain in llmapi.TOKENATOR_URLS:
            current,got=llmapi.change(self.cfg,{"svc":"tokenator","url":domain,"name":"Tokenator","key":"tk","model":"chat-1"},"tk1")
            self.assertEqual(len(got),2)
            self.assertEqual(llmapi.settings(current)["url"],domain)
            other=next(x for x in llmapi.TOKENATOR_URLS if x!=domain)
            url,headers=llmapi.catalog_request(got[-1],{"svc":"tokenator","url":other})
            self.assertEqual(url,other+"/models")
            self.assertEqual(headers["Authorization"],"Bearer tk")
            with self.assertRaises(ValueError):llmapi.catalog_request(got[-1],{"svc":"tokenator","url":"https://wrong.example/v1"})

    def test_enable_existing_profile_and_off_preserve_settings(self):
        current,got=llmapi.change(self.cfg,{'on':False},'unused')
        self.assertFalse(current['on'])
        switched,profiles=llmapi.change({'llm_api':current,'llm_profiles':got},{'select':'old','enable':True},'unused')
        self.assertTrue(switched['on'])
        self.assertEqual(switched['model'],'cx/gpt')
        self.assertEqual(switched['key'],'test:fake')
        self.assertEqual(len(profiles),1)
        broken={**got[0],'key':''}
        with self.assertRaises(ValueError):llmapi.change({'llm_api':current,'llm_profiles':[broken]},{'select':'old','enable':True},'unused')

    def test_speech_only_download_does_not_install_llm(self):
        async def run():
            class Req:
                async def json(self): return {"speech_only":True}
            state=SimpleNamespace(agent_installer=None,config={"engine":"managed"},
                     llm_variant=AsyncMock(return_value="test"),llm=SimpleNamespace(root=Path("mock")),
                     session=None,broadcast=AsyncMock())
            with patch("server.engine.Installer",return_value=object()),patch("server.speech.install",new_callable=AsyncMock) as speech,patch("server.ag.install",new_callable=AsyncMock) as llm:
                result=await App.h_agent_install(state,Req())
                await asyncio.sleep(0)
                self.assertEqual(result.status,200)
                speech.assert_awaited_once()
                llm.assert_not_awaited()
                self.assertIsNone(state.agent_installer)
        asyncio.run(run())

    def test_catalog_parsing(self):
        got=llmapi.catalog_models({"data":[{"id":"b"},{"id":"a","name":"Alpha"},{"id":"a","name":"Alpha"},{"id":"pic","architecture":{"output_modalities":["image"]}},{"not_model":"x"}]})
        self.assertEqual(got,[{"id":"a","name":"Alpha"},{"id":"b","name":"b"}])
        self.assertEqual(llmapi.catalog_models({"data":[]}),[])
        with self.assertRaises(ValueError):llmapi.catalog_models({"error":"bad"})

    def test_backend_get_only_no_config_change(self):
        requests=[]
        class Req:
            async def json(self):return {"id":"old","svc":"anymodel"}
        class Resp:
            status=200
            async def __aenter__(self):return self
            async def __aexit__(self,*a):pass
            async def json(self,**kw):return {"data":[{"id":"chat1"}]}
        def get(url,**kw):
            requests.append((url,kw))
            return Resp()
        state=SimpleNamespace(config=SimpleNamespace(data=self.cfg),session=SimpleNamespace(get=get))
        result=asyncio.run(App.h_llmapi_models(state,Req()))
        self.assertEqual(json.loads(result.text),{"ok":True,"models":[{"id":"chat1","name":"chat1"}]})
        self.assertEqual(requests[0][0],"https://anymodel.org/v1/models")
        self.assertFalse(requests[0][1]["allow_redirects"])
        self.assertEqual(self.cfg["llm_api"]["model"],"cx/gpt")

if __name__=='__main__':unittest.main()
