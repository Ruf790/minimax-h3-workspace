import sys,pathlib,json,unittest
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]))
import ideogram,catalog,agent
M={'ideogram_unet':'Ideogram 4.6/ideogram_4.6_int8_convrot.safetensors','qwen_clip':'Qwen image 2.1/qwen3vl_8b_int8_convrot.safetensors','flux_vae':'3D/flux2-vae.safetensors','ideogram_magic_lora':'magic.safetensors'}
caption='{"high_level_description":"Poster","compositional_deconstruction":{"background":"White","elements":[{"type":"text","text":"HELLO","desc":"Bold headline"}]}}'
class TestIdeogram(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(ideogram.size('2:3',2),(1184,1760))
        self.assertEqual(ideogram.size('2:3',4),(1664,2496))
        for ar in ('1:1','2:3','16:9','9:16','3:4','21:9'):
            for mp in ideogram.PRESETS:
                w,h=ideogram.size(ar,mp);self.assertEqual(w%32,0);self.assertEqual(h%32,0);self.assertLessEqual(w*h,4096**2)
        self.assertEqual(ideogram.size('1:1',16),(4096,4096))
        self.assertEqual(ideogram.size('1:1',2,8192,2048),(8192,2048))
        with self.assertRaises(ValueError):ideogram.size('1:1',2,8192,8192)
    def test_graph_modes(self):
        for mode,text in [('text',''),('magic',''),('magic',caption),('agent',caption)]:
            g,st=ideogram.graph(M,'A graphic',1024,1024,123,mode,text)
            self.assertEqual('7' in g,mode=='magic' and not text)
            self.assertEqual(g['9']['inputs']['clip'],['2',0])
            self.assertEqual(g['2']['inputs']['type'],'ideogram4')
            self.assertEqual(g['15']['inputs']['steps'],12)
            self.assertEqual(g['15']['inputs']['alpha'],.25)
            self.assertEqual(g['12']['class_type'],'BasicGuider')
            self.assertEqual(g['11']['inputs']['noise_seed'],123)
            self.assertEqual(g['18']['class_type'],'SaveImage')
        with self.assertRaises(ValueError):ideogram.graph(M,'A graphic',1024,1024,123,'agent','')
        g=ideogram.magic_graph(M,'poster',1024,1024)
        self.assertEqual(g['52']['inputs']['source'],['7',0])
        self.assertNotIn('13',g)
    def test_quality_options(self):
        opts=ideogram.options({"ideo_steps":"18","ideo_sampler":"heun","ideo_mu":"1.5","ideo_std":"2","ideo_alpha":"0"},["euler","heun"])
        g,_=ideogram.graph(M,"Poster",1024,1024,987,opts=opts)
        self.assertEqual(g["10"]["inputs"]["sampler_name"],"heun")
        self.assertEqual(g["15"]["inputs"],{"width":1024,"height":1024,"steps":18,"mu":1.5,"std":2.0,"alpha":0.0})
        self.assertEqual(g["11"]["inputs"]["noise_seed"],987)
        for invalid in ({"ideo_sampler":"fake"},{"ideo_steps":"201"},{"ideo_std":"0.01"},{"ideo_alpha":"3"}):
            with self.assertRaises(ValueError):ideogram.options(invalid)
        self.assertEqual(ideogram.size("1:1",.25),(512,512))
        self.assertEqual(ideogram.size("1:1",.25,256,256),(256,256))
    def test_edit_graph(self):
        cap=json.dumps({"instruction_caption":{"high_level_instruction":"Change the square","content_change_instructions":[{"type":"object_add","desc":"Add a dot"}],"content_that_stay_the_same":[],"style_change_instructions":[],"style_that_stay_the_same":[]}})
        o=ideogram.edit_options({"ideo_steps":"15","ideo_threshold":"25","ideo_small_refs":"1"})
        g,st=ideogram.edit_graph(M,"edit",["source.png","ref.png"],512,768,27,"agent",cap,o,"mask.png")
        self.assertEqual(g["59"]["inputs"]["images.image0"],["101",0])
        self.assertEqual(g["59"]["inputs"]["images.image1"],["104",0])
        self.assertEqual(g["59"]["inputs"]["vae"],["3",0])
        self.assertEqual(g["13"]["inputs"]["latent_image"],["59",2])
        self.assertEqual(g["61"]["inputs"]["reference"],["101",0])
        self.assertEqual(g["61"]["inputs"]["mask"],["82",0])
        self.assertEqual(g["61"]["inputs"]["change_threshold"],25)
        self.assertEqual(g["18"]["inputs"]["images"],["61",0])
        self.assertEqual(g["15"]["inputs"]["steps"],15)
        self.assertNotIn("7",g)
        g=ideogram.edit_magic_graph(M,"edit",["source.png","ref.png"],512,768)
        self.assertEqual(g["7"]["inputs"]["images.image1"],["101",0])
        self.assertEqual(g["7"]["inputs"]["images.image2"],["104",0])
        self.assertEqual(g["104"]["inputs"]["resize_type.multiple"],32)
        g,_=ideogram.edit_graph(M,"edit",["source.png"],512,768,27,opts=ideogram.edit_options({"ideo_snapback":"0"}))
        self.assertNotIn("61",g);self.assertEqual(g["18"]["inputs"]["images"],["14",0])
        with self.assertRaises(ValueError):ideogram.validate_edit_caption(caption)
        with self.assertRaises(ValueError):ideogram.edit_size({"width":"520","height":"768"})
    def test_composition_graphs(self):
        import workflows as wf
        editcap=json.dumps({"instruction_caption":{"high_level_instruction":"New composition","content_change_instructions":[],"content_that_stay_the_same":[],"style_change_instructions":[],"style_that_stay_the_same":[]}})
        for refs,cap in (([],caption),(["portrait.png","place.png"],editcap)):
            for mode in ("text","magic","agent"):
                caps=ideogram.composition_captions(json.dumps([json.loads(cap)]*2),bool(refs),2) if mode=="agent" else []
                g,st,titles,decoded=ideogram.composition_graph(M,["shot 1","shot 2"],refs,672,384,14,mode,caps,ideogram.options({}),True)
                wf._glue(g,st,titles,decoded,"black")
                self.assertEqual(g["1007"]["class_type"],"EmptyFlux2LatentImage")
                self.assertEqual(g["1007"]["inputs"]["width"],672)
                self.assertEqual(g["1008"]["inputs"]["latent_image"],["1007",0])
                self.assertEqual(g["1023"]["inputs"]["noise_seed"],15)
                self.assertEqual(titles,{"1010":"Кадр 1","1030":"Кадр 2","500":"Лист раскадровки"})
                self.assertFalse(any(n["class_type"]=="Ideogram46Snapback" for n in g.values()))
                self.assertEqual("1002" in g,bool(refs))
                if refs:
                    self.assertEqual(g["1002"]["inputs"]["images.image1"],["105",0])
                    self.assertNotEqual(g["101"]["class_type"],"ImageScale")
                self.assertEqual("1000" in g,mode=="magic")
            g=ideogram.composition_magic_graph(M,["shot1","shot2"],refs,672,384)
            self.assertEqual(g["52"]["inputs"]["source"],["1000",0])
            self.assertEqual(g["53"]["inputs"]["source"],["1020",0])
            if refs:self.assertEqual(g["1000"]["inputs"]["images.image2"],["105",0])
        with self.assertRaises(ValueError):ideogram.composition_captions('[]',False,2)
        self.assertIn("JSON-массив",agent.system_prompt("rules","ideogramt",{"composition":"story","frame_count":2}))
        self.assertIn("фото",agent.system_prompt("rules","ideograme",{"composition":"sheet","panels":6}))
    def test_caption(self):
        self.assertEqual(json.loads(ideogram.validate_caption(caption))['compositional_deconstruction']['elements'][0]['text'],'HELLO')
        with self.assertRaises(ValueError):ideogram.validate_caption('{"instruction_caption":{}}')
        with self.assertRaises(ValueError):ideogram.validate_caption('{"compositional_deconstruction":{"background":"white","elements":[{"type":"obj","bbox":[99,99,20,30],"desc":"x"}]}}')
    def test_catalog_and_agent(self):
        self.assertEqual(catalog.MODE_ROLES['ideogram'],['ideogram_unet','qwen_clip','flux_vae'])
        self.assertEqual(catalog.MODE_OPTIONAL['ideogram'],['ideogram_magic_lora'])
        self.assertTrue(catalog.VARIANTS['ideogram_unet']['int8']['gated'])
        self.assertEqual(agent.IMAGE_SKILLS['ideogramt'],'ideogram-4-6')
        self.assertIn('JSON',agent.system_prompt('skill rules','ideogramt',{'aspect':'2:3'}))
        self.assertIn('instruction_caption',agent.system_prompt('skill rules','ideograme',{}))
        self.assertEqual(agent.IMAGE_SKILLS['ideograme'],'ideogram-4-6')

if __name__=='__main__':unittest.main()
