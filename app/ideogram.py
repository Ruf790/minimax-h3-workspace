"""Ideogram 4.6 local text-to-image graph, from the supplied official ComfyUI API workflow."""
import json
import math
import re

MAX_PIXELS = 4096*4096
REPO = "ideogram-ai/Ideogram-4.6-dev-Comfy"
ROLES = ("ideogram_unet", "qwen_clip", "flux_vae")
MAGIC_ROLE = "ideogram_magic_lora"
PRESETS = (.25, .5, 1., 1.5, 2., 4., 8., 12., 16.)
DEFAULT = {"steps":12, "mu":1.25, "std":2.25, "alpha":0.25}

def size(aspect, mp, width=None, height=None):
    if width or height:
        try:
            w,h=int(width),int(height)
        except (ValueError,TypeError):
            raise ValueError("Укажите две стороны изображения.")
        if not 256 <= w <= 8192 or not 256 <= h <= 8192:
            raise ValueError("Размер Ideogram: от 256 до 8192 пикселей на сторону.")
        if w%16 or h%16:
            raise ValueError("Стороны должны быть кратны 16.")
    else:
        try:
            a,b=map(int,aspect.split(":")); mp=float(mp)
        except (TypeError,ValueError):
            raise ValueError("Неверный формат или мегапиксели.")
        if mp not in PRESETS or a <= 0 or b <= 0 or max(a,b)>6*min(a,b):
            raise ValueError("Недопустимое разрешение Ideogram.")
        scale=math.sqrt(mp*1024*1024/(a*b))
        w=round(a*scale/32)*32; h=round(b*scale/32)*32
        # ResolutionSelector rounds each side independently; cap the actual area.
        while w*h>MAX_PIXELS:
            if w/a>=h/b:w-=32
            else:h-=32
    if not 256 <= min(w,h) <= max(w,h) <= 8192 or w*h>MAX_PIXELS or max(w,h)>6*min(w,h):
        raise ValueError("Площадь не должна превышать 16 777 216 пикселей; формат не шире 6:1.")
    return w,h

def options(form, samplers=("euler",)):
    out={}
    for k,(lo,hi) in {"steps":(1,200),"mu":(-10,10),"std":(.1,5),"alpha":(0,2)}.items():
        try:
            value=float(form.get("ideo_"+k,DEFAULT[k]) or DEFAULT[k])
        except (ValueError,TypeError):
            raise ValueError("Неверное значение "+k)
        if not math.isfinite(value) or not lo<=value<=hi or k=="steps" and value!=int(value):
            raise ValueError("Недопустимое значение "+k)
        out[k]=int(value) if k=="steps" else value
    sampler=str(form.get("ideo_sampler") or "euler")
    if sampler not in samplers or "cfg_pp" in sampler or "cfgpp" in sampler:
        raise ValueError("Сэмплер не поддерживается этим workflow Ideogram.")
    out["sampler"]=sampler
    return out

def validate_caption(text):
    text=str(text or "").strip()
    match=re.fullmatch(r"[\x60]{3}(?:json)?\s*(.*?)\s*[\x60]{3}",text,re.S|re.I)
    if match:text=match[1].strip()
    try:obj=json.loads(text)
    except (TypeError,ValueError):raise ValueError("JSON-промпт некорректен: проверьте синтаксис.")
    if not isinstance(obj,dict) or set(obj)-{"high_level_description","style_description","compositional_deconstruction"}:
        raise ValueError("Нужен структурированный JSON Ideogram для генерации по тексту, без лишних полей.")
    comp=obj.get("compositional_deconstruction")
    if not isinstance(comp,dict) or set(comp)!={"background","elements"} or not isinstance(comp["background"],str) or not isinstance(comp["elements"],list):
        raise ValueError("JSON должен содержать compositional_deconstruction: background и elements.")
    def palette(val,limit):
        return isinstance(val,list) and len(val)<=limit and all(isinstance(x,str) and re.fullmatch(r"#[0-9A-Fa-f]{6}",x) for x in val)
    if "high_level_description" in obj and not isinstance(obj["high_level_description"],str):
        raise ValueError("high_level_description должен быть текстом.")
    ordered={}
    if "high_level_description" in obj:ordered["high_level_description"]=obj["high_level_description"]
    if "style_description" in obj:
        s=obj["style_description"]
        if not isinstance(s,dict) or not {"aesthetics","lighting","medium"}<=set(s) or ("photo" in s)==("art_style" in s) or set(s)-{"aesthetics","lighting","medium","photo","art_style","color_palette"}:
            raise ValueError("В style_description нужна одна форма: photo или art_style.")
        if any(not isinstance(s[k],str) for k in s if k!="color_palette") or "color_palette" in s and not palette(s["color_palette"],16):
            raise ValueError("Неверное описание стиля или палитра.")
        keys=("aesthetics","lighting","photo","medium","color_palette") if "photo" in s else ("aesthetics","lighting","medium","art_style","color_palette")
        ordered["style_description"]={k:s[k] for k in keys if k in s}
    elements=[]
    for e in comp["elements"]:
        if not isinstance(e,dict) or e.get("type") not in ("obj","text") or not isinstance(e.get("desc"),str) or set(e)-{"type","bbox","text","desc","color_palette"}:
            raise ValueError("Некорректный элемент JSON: нужны type и desc.")
        if (e["type"]=="text")!=("text" in e) or "text" in e and not isinstance(e["text"],str):
            raise ValueError("Только элементы type=text должны содержать text.")
        if "bbox" in e:
            b=e["bbox"]
            if not isinstance(b,list) or len(b)!=4 or any(type(x)!=int or not 0<=x<=1000 for x in b) or b[0]>=b[2] or b[1]>=b[3]:
                raise ValueError("Некорректные координаты bbox.")
        if "color_palette" in e and not palette(e["color_palette"],5):raise ValueError("Некорректная палитра элемента.")
        elements.append({k:e[k] for k in ("type","bbox","text","desc","color_palette") if k in e})
    ordered["compositional_deconstruction"]={"background":comp["background"],"elements":elements}
    return json.dumps(ordered,ensure_ascii=False,separators=(",",":"))

def _node(cls,**inputs):
    return {"class_type":cls,"inputs":inputs}

def _loaders(m):
    return {"1":_node("UNETLoader",unet_name=m["ideogram_unet"],weight_dtype="default"),
            "2":_node("CLIPLoader",clip_name=m["qwen_clip"],type="ideogram4",device="default")}

def _magic(g,m,prompt,w,h,seed):
    g["4"]=_node("LoraLoader",lora_name=m[MAGIC_ROLE],strength_model=0,strength_clip=1,model=["1",0],clip=["2",0])
    g["7"]=_node("Ideogram46MagicPrompt",prompt=prompt,seed=seed,max_length=8192,temperature=.7,top_k=20,top_p=.8,clip=["4",1],width=w,height=h)
    return ["7",0]

def magic_graph(m,prompt,w,h,seed=42):
    g=_loaders(m)
    out=_magic(g,m,prompt,w,h,seed)
    g["52"]=_node("PreviewAny",source=out)
    return g

def graph(m,prompt,w,h,seed,mode="text",caption="",opts=None):
    opts=opts or DEFAULT
    g=_loaders(m)
    text=validate_caption(caption) if caption else prompt
    if mode=="agent" and not caption:raise ValueError("Сначала сформируйте JSON с помощью Агента.")
    if mode=="magic" and not caption:text=_magic(g,m,prompt,w,h,42)
    g.update({
        "3":_node("VAELoader",vae_name=m["flux_vae"]),
        "9":_node("CLIPTextEncode",text=text,clip=["2",0]),
        "10":_node("KSamplerSelect",sampler_name=opts.get("sampler","euler")),
        "11":_node("RandomNoise",noise_seed=seed),
        "12":_node("BasicGuider",model=["1",0],conditioning=["9",0]),
        "13":_node("SamplerCustomAdvanced",noise=["11",0],guider=["12",0],sampler=["10",0],sigmas=["15",0],latent_image=["17",0]),
        "14":_node("VAEDecode",samples=["13",0],vae=["3",0]),
        "15":_node("Ideogram4Scheduler",width=w,height=h,**{k:opts[k] for k in DEFAULT}),
        "17":_node("EmptyFlux2LatentImage",width=w,height=h,batch_size=1),
        "18":_node("SaveImage",filename_prefix="H3Workspace/ideogram46",images=["14",0])})
    stages={k:"load" for k in ("1","2","3","4") if k in g}
    stages.update({"9":"encode","10":"encode","11":"encode","12":"encode","15":"encode","17":"encode","13":"sample","14":"decode","18":"save"})
    if "7" in g:stages["7"]="encode"
    return g,stages


# Image Edit, official graph image_ideogram_4_6_image_edit.json
EDIT_FIELDS=("high_level_instruction","content_change_instructions","content_that_stay_the_same","style_change_instructions","style_that_stay_the_same")
def validate_edit_caption(text):
    text=str(text or "").strip()
    match=re.fullmatch(r"[\x60]{3}(?:json)?\s*(.*?)\s*[\x60]{3}",text,re.S|re.I)
    if match:text=match[1].strip()
    try:obj=json.loads(text)
    except (ValueError,TypeError):raise ValueError("JSON-инструкция редактирования некорректна.")
    if not isinstance(obj,dict) or set(obj)!={"instruction_caption"}:
        raise ValueError("Для редактирования нужен JSON instruction_caption.")
    body=obj["instruction_caption"]
    if not isinstance(body,dict) or set(body)!=set(EDIT_FIELDS) or not isinstance(body[EDIT_FIELDS[0]],str):
        raise ValueError("instruction_caption должен содержать пять полей редактирования.")
    for key in EDIT_FIELDS[1:]:
        if not isinstance(body[key],list) or any(not isinstance(x,dict) or set(x)!={"type","desc"} or not all(isinstance(v,str) for v in x.values()) for x in body[key]):
            raise ValueError("Поля изменений и сохранения — массивы объектов type и desc.")
    return json.dumps({"instruction_caption":{k:body[k] for k in EDIT_FIELDS}},ensure_ascii=False,separators=(",",":"))

def edit_options(form,samplers=("euler",)):
    o=options(form,samplers)
    for k,default,lo,hi in (("threshold",15.,0.,255.),("blur",8.,0.,64.),("feather",60.,0.,512.)):
        try:v=float(form.get("ideo_"+k,default))
        except (ValueError,TypeError):raise ValueError("Неверный параметр Snapback: "+k)
        if not math.isfinite(v) or not lo<=v<=hi:raise ValueError("Параметр Snapback вне диапазона: "+k)
        o[k]=v
    o["snapback"]=form.get("ideo_snapback","1")!="0"
    o["shade_match"]=form.get("ideo_shade","1")!="0"
    o["small_refs"]=form.get("ideo_small_refs","0")=="1"
    return o

def edit_size(form):
    w,h=size("1:1",2,form.get("width"),form.get("height"))
    if not form.get("width") or not form.get("height") or w%32 or h%32:raise ValueError("Для правки нужны стороны, кратные 32.")
    return w,h

def _edit_images(g,refs,w,h,small_refs=False):
    if not 1<=len(refs)<=5: raise ValueError("Загрузите исходное изображение и до четырёх референсов.")
    result=[]
    for i,name in enumerate(refs):
        load=str(100+i*3);resize=str(101+i*3)
        g[load]=_node("LoadImage",image=name)
        if i==0:
            g[resize]=_node("ImageScale",image=[load,0],upscale_method="lanczos",width=w,height=h,crop="disabled")
        else:
            ins=[load,0]
            if small_refs:
                pre=str(102+i*3)
                g[pre]=_node("ResizeImageMaskNode",input=ins,scale_method="lanczos",resize_type="scale total pixels",**{"resize_type.megapixels":1.0})
                ins=[pre,0]
            g[resize]=_node("ResizeImageMaskNode",input=ins,scale_method="lanczos",resize_type="stretch to multiple",**{"resize_type.multiple":32})
        result.append([resize,0])
    return result

def edit_magic_graph(m,prompt,refs,w,h,small_refs=False):
    g=_loaders(m)
    images=_edit_images(g,refs,w,h,small_refs)
    out=_magic(g,m,prompt,w,h,42)
    g["7"]["inputs"].update({f"images.image{i+1}":im for i,im in enumerate(images)})
    g["52"]=_node("PreviewAny",source=out)
    return g

def edit_graph(m,prompt,refs,w,h,seed,mode="text",caption="",opts=None,mask=None):
    opts=opts or edit_options({})
    g=_loaders(m)
    images=_edit_images(g,refs,w,h,opts.get("small_refs",False))
    text=validate_edit_caption(caption) if caption else prompt
    if mode=="agent" and not caption:raise ValueError("Сначала сформируйте JSON редактирования.")
    if mode=="magic" and not caption:
        text=_magic(g,m,prompt,w,h,42)
        g["7"]["inputs"].update({f"images.image{i+1}":im for i,im in enumerate(images)})
    g.update({
        "3":_node("VAELoader",vae_name=m["flux_vae"]),
        "9":_node("CLIPTextEncode",clip=["2",0],text=text),
        "59":_node("ReferenceMultiLatent",resolution="keep resolution",positive=["9",0],vae=["3",0],**{f"images.image{i}":im for i,im in enumerate(images)}),
        "10":_node("KSamplerSelect",sampler_name=opts.get("sampler","euler")),
        "11":_node("RandomNoise",noise_seed=seed),
        "12":_node("BasicGuider",model=["1",0],conditioning=["59",0]),
        "13":_node("SamplerCustomAdvanced",noise=["11",0],guider=["12",0],sampler=["10",0],sigmas=["15",0],latent_image=["59",2]),
        "14":_node("VAEDecode",samples=["13",0],vae=["3",0]),
        "15":_node("Ideogram4Scheduler",width=w,height=h,**{k:opts[k] for k in DEFAULT}),
    })
    result=["14",0]
    if opts.get("snapback",True):
        g["61"]=_node("Ideogram46Snapback",image=result,reference=images[0],change_threshold=opts["threshold"],blur=opts["blur"],feather=opts["feather"],shade_match=opts["shade_match"])
        if mask:
            g["80"]=_node("LoadImage",image=mask)
            g["81"]=_node("ImageScale",image=["80",0],upscale_method="nearest-exact",width=w,height=h,crop="disabled")
            g["82"]=_node("ImageToMask",image=["81",0],channel="red")
            g["61"]["inputs"]["mask"]=["82",0]
        result=["61",0]
    elif mask:raise ValueError("Чтобы использовать маску, включите Snapback.")
    g["18"]=_node("SaveImage",images=result,filename_prefix="H3Workspace/ideogram46_edit")
    stages={k:"encode" for k in g}
    stages.update({k:"load" for k in ("1","2","3","4") if k in g})
    stages.update({"13":"sample","14":"decode","18":"save"})
    if "61" in g:stages["61"]="decode"
    return g,stages

# New compositions: references condition the scene but never determine its output shape.
# The native edit workflow's empty latent follows reference 1; for a new canvas use
# an independent EmptyFlux2LatentImage and keep each reference's original proportions.
def composition_captions(text, has_refs, count=0):
    validate=validate_edit_caption if has_refs else validate_caption
    if not count:
        return [validate(text)]
    raw=str(text or "").strip()
    fence=re.fullmatch(r"[`]{3}(?:json)?\s*(.*?)\s*[`]{3}",raw,re.S|re.I)
    if fence:raw=fence[1].strip()
    try:items=json.loads(raw)
    except (ValueError,TypeError):raise ValueError("Нужен JSON-массив промптов по кадрам.")
    if not isinstance(items,list) or len(items)!=count:
        raise ValueError(f"Нужно {count} JSON-промптов, по одному на кадр.")
    return [validate(json.dumps(item,ensure_ascii=False)) for item in items]

def _composition_base(m,refs,small_refs=False):
    if len(refs)>5:raise ValueError("Не более пяти референсов.")
    g=_loaders(m)
    g["3"]=_node("VAELoader",vae_name=m["flux_vae"])
    images=[]
    for i,name in enumerate(refs):
        load,resize,align=map(str,(100+i*3,101+i*3,102+i*3))
        g[load]=_node("LoadImage",image=name)
        g[resize]=_node("ResizeImageMaskNode",input=[load,0],scale_method="lanczos",
                         resize_type="scale total pixels",**{"resize_type.megapixels":1.0 if small_refs else 2.0})
        g[align]=_node("ResizeImageMaskNode",input=[resize,0],scale_method="lanczos",
                        resize_type="stretch to multiple",**{"resize_type.multiple":32})
        images.append([align,0])
    return g,images

def _composition_magic(g,m,images,prompt,w,h,node):
    if "4" not in g:g["4"]=_node("LoraLoader",lora_name=m[MAGIC_ROLE],strength_model=0,strength_clip=1,model=["1",0],clip=["2",0])
    g[node]=_node("Ideogram46MagicPrompt",prompt=prompt,seed=42,max_length=8192,temperature=.7,top_k=20,top_p=.8,clip=["4",1],width=w,height=h,
                  **{f"images.image{i+1}":im for i,im in enumerate(images)})
    return [node,0]

def composition_magic_graph(m,prompts,refs,w,h,small_refs=False):
    g,images=_composition_base(m,refs,small_refs)
    for i,prompt in enumerate(prompts):
        source=_composition_magic(g,m,images,prompt,w,h,str(1000+i*20))
        g[str(52+i)]=_node("PreviewAny",source=source)
    return g

def composition_graph(m,prompts,refs,w,h,seed,mode="text",captions=None,opts=None,frames=False):
    opts=opts or DEFAULT;captions=captions or []
    if mode=="agent" and len(captions)!=len(prompts):raise ValueError("Сначала сформируйте JSON.")
    if captions and len(captions)!=len(prompts):raise ValueError("Количество JSON не совпадает с числом кадров.")
    g,images=_composition_base(m,refs,opts.get("small_refs",False))
    stages={k:"encode" for k in g};titles={};decoded=[]
    for i,prompt in enumerate(prompts):
        base=1000+i*20
        nodes=[str(base+j) for j in range(10)]
        magic,enc,cond,noise,sampler,guide,sig,latent,sample,decode=nodes
        text=captions[i] if captions else prompt
        if mode=="magic" and not captions:
            text=_composition_magic(g,m,images,prompt,w,h,magic);stages[magic]="encode"
        g[enc]=_node("CLIPTextEncode",clip=["2",0],text=text)
        positive=[enc,0]
        if images:
            g[cond]=_node("ReferenceMultiLatent",resolution="keep resolution",positive=positive,vae=["3",0],
                          **{f"images.image{k}":im for k,im in enumerate(images)})
            positive=[cond,0];stages[cond]="encode"
        g[noise]=_node("RandomNoise",noise_seed=(seed+i)%(2**64))
        g[sampler]=_node("KSamplerSelect",sampler_name=opts.get("sampler","euler"))
        g[guide]=_node("BasicGuider",model=["1",0],conditioning=positive)
        g[sig]=_node("Ideogram4Scheduler",width=w,height=h,**{k:opts[k] for k in DEFAULT})
        g[latent]=_node("EmptyFlux2LatentImage",width=w,height=h,batch_size=1)
        g[sample]=_node("SamplerCustomAdvanced",noise=[noise,0],guider=[guide,0],sampler=[sampler,0],sigmas=[sig,0],latent_image=[latent,0])
        g[decode]=_node("VAEDecode",samples=[sample,0],vae=["3",0])
        out=str(base+10)
        g[out]=_node("SaveImage",images=[decode,0],filename_prefix="H3Workspace/ideogram46_story_frame" if frames else "H3Workspace/ideogram46_composition")
        stages.update({k:"encode" for k in (enc,noise,sampler,guide,sig,latent)})
        stages.update({sample:"sample",decode:"decode",out:"save"})
        if frames:titles[out]=f"Кадр {i+1}"
        decoded.append([decode,0])
    stages.update({k:"load" for k in ("1","2","3","4") if k in g})
    return g,stages,titles,decoded
