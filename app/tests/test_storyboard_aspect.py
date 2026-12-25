"""Storyboard dimensions and actual graph dispatch, no local/remote jobs."""
import asyncio, pathlib, sys, unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]))
import server,workflows as wf,mossimg,ideogram

class Fake:
    ideogram_composition=server.App.ideogram_composition
    model_names={}
    async def read_image_form(self,req):return req
    async def need_models(self,*args):pass
    async def ideogram_models(self,**kw):return dict(ideogram_unet="unet",qwen_clip="clip",flux_vae="vae",ideogram_magic_lora="lora")
    async def ideogram_samplers(self):return ["euler"]
    def tuned(self,g,*args):return g
    def with_loras(self,g,*args):return g
    async def queue(self,g,s,m,**kw):return g,s,m,kw

class StoryAspect(unittest.TestCase):
    def test_sizes_and_dispatch(self):
        for engine in ("qwen","flux","h3img","moss"):
            for ar in ("16:9","9:16","1:1","4:3","3:4","3:2","2:3","21:9"):
                for separate in (True,False):
                    with self.subTest(engine=engine,aspect=ar,separate=separate):
                        form={"engine":engine,"kind":"story","frames":"1" if separate else "0","aspect":ar,"size":"8" if engine=="h3img" else "1","moss_mp":"1","prompt":"1: first"+chr(10)+"2: second","_extra":[]}
                        sz=server.storyboard_size(form,engine,separate)
                        a,b=map(int,ar.split(":"));self.assertLess(abs(sz[0]/sz[1]-a/b),.08)
                        if separate:
                            vendor=mossimg if engine=="moss" else wf
                            name={"qwen":"qwen_frames_graph","flux":"flux_frames_graph","h3img":"h3img_frames_graph","moss":"frames_graph"}[engine]
                            with patch.object(vendor,name,return_value=({}, {}, {})) as build:
                                _,_,meta,_=asyncio.run(server.App.h_generate_qwen(Fake(),(form,None,42)))
                                sent=build.call_args.args[5] if engine=="moss" else build.call_args.kwargs["size"]
                        else:
                            vendor=mossimg if engine=="moss" else wf
                            name={"qwen":"qwen_t2i_graph","flux":"flux_t2i_graph","h3img":"h3img_story_graph","moss":"t2i_graph"}[engine]
                            with patch.object(vendor,name,return_value=({}, {})) as build:
                                _,_,meta,_=asyncio.run(server.App.h_generate_qwen(Fake(),(form,None,42)))
                                args=build.call_args.args
                                sent=args[4] if engine=="h3img" else tuple(args[3:5]) if engine=="qwen" else tuple(args[2:4])
                        self.assertEqual(sent,sz);self.assertEqual(meta["aspect"],ar)
    def test_ideogram(self):
        for ar in ("9:16","1:1","16:9"):
            for separate in (False,True):
                w,h=ideogram.size(ar,1)
                form={"engine":"ideogram","kind":"story","frames":"1" if separate else "0","aspect":ar,"width":str(w),"height":str(h),"prompt":"1: first"+chr(10)+"2: second","_extra":[]}
                g,_,meta,_=asyncio.run(server.App.h_generate_qwen(Fake(),(form,None,42)))
                self.assertEqual(meta["aspect"],ar)
                self.assertEqual((g["1007"]["inputs"]["width"],g["1007"]["inputs"]["height"]),(w,h))
                if separate:self.assertEqual((g["1027"]["inputs"]["width"],g["1027"]["inputs"]["height"]),(w,h))

if __name__=="__main__":unittest.main()
