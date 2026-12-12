"""UltraTex adapter for the local ComfyUI and the Workspace 3D queue."""
import asyncio, hashlib, io, json, re, secrets, shutil, tempfile, uuid, zipfile
from pathlib import Path
from urllib.parse import urlparse
import aiohttp
from aiohttp import web
import nodepacks

U = "Comfy-Org/UltraTex/resolve/42368baa82740df7888146a94989eb9f566651bd/"
PACKS = {
    "s_tools": "https://codeload.github.com/sofiakholina/sofiakholina-s_tools/zip/refs/heads/main",
    "ComfyUI-UltraTex": "https://codeload.github.com/visualbruno/ComfyUI-UltraTex/zip/1f2392308e7d08374cb1c3844afe7e3ee2fadbe0",
}
FILES = {
    "44:3": ("bg_removal_name","background_removal",444473596,"Comfy-Org/BiRefNet/resolve/884af709e9b795d89dafbf97f29c8d6a2386f5c6/background_removal/"),
    "44:6": ("unet_name","diffusion_models",6298490232,"MonsterMMORPG/Wan_GGUF/resolve/fe4537a137f64b8bd73502e50f54e2f57825fed2/FLUX_2_Models/"),
    "44:9": ("vae_name","vae",336211292,U+"vae/"),
    "44:10": ("lora_name","loras",478172752,U+"loras/"),
    "44:88": ("lora_name","loras",1955413970,U+"loras/"),
    "44:12": ("conditioning_name","embeddings",25170136,U+"embeddings/"),
}
LIBS = ["moderngl","glcontext","xatlas","trimesh","scipy"]


def local(app):
    return not app.rh() and urlparse(app.comfy).hostname in ("localhost","127.0.0.1","::1")


async def libraries(py, env):
    if not py:
        return LIBS
    script = """import importlib,json
bad=[]
for lib in %r:
    try: importlib.import_module(lib)
    except Exception: bad.append(lib)
print(json.dumps(bad))""" % LIBS
    code, out = await nodepacks._run(py, ["-c",script], env, 35)
    return LIBS if code else json.loads(out.strip().splitlines()[-1])


async def check(app, root):
    if not local(app):
        raise web.HTTPBadRequest(text="Для текстуринга подключите локальный ComfyUI.")
    g = json.loads((root/"graphs3d/texture.json").read_text(encoding="utf8"))
    g["46"] = {"class_type":"PreviewImage","inputs":{"images":["44:23",1]}}
    md, nd = await app.comfy_dirs()
    py, env = await app.comfy_python(nd) if nd else (None,None)
    async def lookup(cls):
        status, data = await app.comfy_json("GET","/object_info/"+cls,timeout=aiohttp.ClientTimeout(total=30))
        if status != 200 or not isinstance(data,dict):
            raise ValueError(cls)
        return cls,data.get(cls)
    try:
        classes = sorted({n["class_type"] for n in g.values()})
        schemas, missing = await asyncio.gather(asyncio.gather(*(lookup(c) for c in classes)), libraries(py,env))
    except (OSError,ValueError,aiohttp.ClientError,asyncio.TimeoutError) as e:
        raise web.HTTPBadGateway(text="Не удалось проверить ComfyUI. Запустите его и повторите проверку.") from e
    schemas = dict(schemas)
    groups = {k:[] for k in [*PACKS,"ComfyUI"]}
    for c,s in schemas.items():
        key = "s_tools" if c.startswith(("SUltraTex","SLoad","SSave")) else "ComfyUI-UltraTex" if c.startswith("UltraTex") else "ComfyUI"
        if not s or not set(s["input"]["required"]).issubset(next(n["inputs"] for n in g.values() if n["class_type"]==c)):
            groups[key].append(c)
    models = []
    for i,(field,sub,size,repo) in FILES.items():
        n = g[i]
        val = n["inputs"][field]
        file = val.split(chr(92))[-1]
        aliases = [file]
        if i=="44:9":
            file="ultratex_flux2_vae_fp32.safetensors"
            aliases.append(file)
        schema = schemas[n["class_type"]]
        spec = schema["input"]["required"].get(field) if schema else None
        opts = (spec[0] if isinstance(spec[0],list) else spec[1].get("options",[]) if len(spec)>1 else []) if spec else []
        match = val if val in opts else next((p for a in aliases for p in opts if p.replace(chr(92),"/").split("/")[-1].lower()==a.lower()),"")
        if match:
            n["inputs"][field]=match
        models.append(dict(file=file,sub=sub,folder="3D",size=size,found=match,url="https://huggingface.co/"+repo+file))
    return g,dict(groups=groups,packs=PACKS,models=models,libs=LIBS,missing=missing,python=str(py or ""),
                  nodesDir=str(nd or ""),modelsDir=str(md or ""),managed=app.config.get("engine")=="managed",
                  ready=not any(groups.values()) and not missing and all(m["found"] for m in models))


def unpack(root, nodes, key, blob):
    if key=="ComfyUI-UltraTex" and hashlib.sha256(blob).hexdigest()!="41b52891d94527bb4c18398849d9aa78d556e9515194519e079dfedcc5d9f877":
        raise ValueError("Архив UltraTex не прошёл проверку.")
    hashes = json.loads((root/"graphs3d/stools-hashes.json").read_text()) if key=="s_tools" else {}
    target = nodes/key
    if target.is_symlink() or target.resolve().parent!=nodes.resolve():
        raise ValueError("Проверьте папку "+key)
    with zipfile.ZipFile(io.BytesIO(blob)) as z, tempfile.TemporaryDirectory(dir=nodes.parent) as tmp:
        stage=Path(tmp)/key
        stage.mkdir()
        for f in z.infolist():
            rel=f.filename.partition("/")[2]
            if not rel or f.is_dir() or (hashes and rel not in hashes):
                continue
            path=stage/rel
            if not path.resolve().is_relative_to(stage.resolve()) or ":" in rel:
                raise ValueError("Недопустимый путь в архиве")
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(z.read(f))
        for rel,h in hashes.items():
            p=stage/rel
            if not p.is_file() or hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()!=h:
                raise ValueError("Версия s_tools изменилась. Установите её вручную по ссылке и повторите проверку.")
        if not (stage/"__init__.py").is_file():
            raise ValueError("Не найден пакет "+key)
        backup=nodes.parent/(key+"_backup_"+uuid.uuid4().hex[:8])
        if target.exists():
            target.rename(backup)
        try:
            stage.rename(target)
        except Exception:
            if backup.exists():
                backup.rename(target)
            raise


async def prepare(app,root,req):
    body=await req.json()
    _,info=await check(app,root)
    async def install(nodes,emit):
        if info["missing"]:
            py,env=await app.comfy_python(nodes)
            if not py:
                raise RuntimeError("Не найден Python ComfyUI. Укажите папку установки ComfyUI.")
            await emit(dict(state="running",label="Устанавливаю библиотеки UltraTex…"))
            rc,out=await nodepacks._run(py,["-m","pip","install","--only-binary=:all:",*info["missing"]],env)
            if rc or await libraries(py,env):
                raise RuntimeError("Не удалось установить библиотеки. "+out[-420:])
        for key,url in PACKS.items():
            if info["groups"][key]:
                await emit(dict(state="running",label="Устанавливаю "+key))
                async with app.session.get(url) as r:
                    r.raise_for_status()
                    blob=await r.read()
                await asyncio.to_thread(unpack,root,nodes,key,blob)
    step=install if info["missing"] or any(info["groups"][k] for k in PACKS) else None
    return await app.start_prepare("texture",body.get("dir"),[m for m in info["models"] if not m["found"]],step)


def configure(g, form, paths, dest, name):
    def number(key,default,lo,hi):
        v=form.get(key,str(default))
        if not re.fullmatch("[0-9]{1,16}",v) or not lo<=int(v)<=hi:
            raise web.HTTPBadRequest(text=f"{key} — введите целое число от {lo} до {hi}.")
        return int(v)
    seed=secrets.randbelow(2**32) if form.get("random")=="1" else number("seed",42,0,2**53-1)
    steps=number("steps",16,1,100)
    for i in ("44:51","44:93"):
        g[i]["inputs"].update(seed=seed,steps=steps)
    g["61"]["inputs"].update(mesh_path=paths["mesh"],uv_mode="Keep your UV" if form.get("uv")=="keep" else "New UV")
    for field,i in zip(("front","back","left","right"),("1","62","63","64")):
        g[i]["inputs"]["image"]=paths.get(field,"")
    size=number("size",2048,512,8192)
    if size%512 or form.get("views","6") not in ("6","10"):
        raise web.HTTPBadRequest(text="Проверьте размер текстуры и количество видов.")
    g["44:23"]["inputs"].update(texture_size=size,view_count=form.get("views","6"))
    g["48"]["inputs"].update(folder=str(dest),filename_prefix=name,format="glb",autosave=True)
    return seed


async def run(app,root,req):
    if not local(app):
        raise web.HTTPBadRequest(text="Подключите локальный ComfyUI.")
    reader=await req.multipart()
    form,uploads={},{}
    run_id=uuid.uuid4().hex[:8]
    async for part in reader:
        if part.name in ("mesh","front","back","left","right"):
            ext=Path(part.filename or "").suffix.lower()
            if ext not in ((".glb",".obj",".fbx",".ply",".stl") if part.name=="mesh" else (".png",".jpg",".jpeg",".webp")):
                raise web.HTTPBadRequest(text="Неподдерживаемый тип файла.")
            data=bytes(await part.read())
            if not data:
                raise web.HTTPBadRequest(text="Пустой файл.")
            uploads[part.name]=(ext,data)
        else:
            form[part.name]=(await part.text()).strip()
    if not {"mesh","front"}<=uploads.keys():
        raise web.HTTPBadRequest(text="Загрузите модель и вид спереди.")
    g,info=await check(app,root)
    if not info["ready"]:
        raise web.HTTPBadRequest(text="Проверьте ноды, библиотеки и модели в начале страницы.")
    name=re.sub(r"[^\w-]+","_",form.get("name","")).strip("_")[:48] or "texture"
    dest=app.td_staging()
    seed=configure(g,form,{"mesh":""},dest,name+"_"+run_id)
    for key,(ext,data) in uploads.items():
        filename=f"tex_{run_id}_{key}{ext}"
        if key=="mesh":
            status,res=await app.comfy_json("POST","/s_tools/upload_mesh",params={"name":filename},data=data,headers={"Content-Type":"application/octet-stream"})
            if status!=200 or not res.get("path"):
                raise web.HTTPBadGateway(text="Не удалось передать модель. Проверьте s_tools и свободное место.")
            g["61"]["inputs"]["mesh_path"]=res["path"]
        else:
            fd=aiohttp.FormData()
            fd.add_field("image",data,filename=filename,content_type="application/octet-stream")
            status,res=await app.comfy_json("POST","/upload/image",data=fd)
            if status!=200 or not res.get("name"):
                raise web.HTTPBadGateway(text="ComfyUI не принял изображение.")
            g[dict(front="1",back="62",left="63",right="64")[key]]["inputs"]["image"]=res["name"]
    stages={i:("sample" if i=="44:93" else "sample2" if i=="44:51" else "save" if i=="48" else "decode" if i in ("44:23","44:94","44:95") else "encode") for i in g}
    td=dict(run=run_id,autosave=True,dest=str(app.td_dest()/("Textures_"+run_id)),format="glb",variant="texture",seed=seed,name=name)
    return await app.queue(g,stages,dict(mode="td",sub="3D текстуринг",prompt=name,aspect="",q="",len=0.0,res="",seed=seed,td=td))


async def finish(app,td,outputs,files):
    source=Path(files[0]["path"])
    td["preview"]=source.name
    folder=Path(td["dest"])
    try:
        folder.mkdir(parents=True,exist_ok=True)
        target=folder/(td["name"]+".glb")
        await asyncio.to_thread(shutil.copyfile,source,target)
        files[0].update(path=str(target),name=target.name)
    except OSError as e:
        td["warning"]=f"Не удалось сохранить GLB в папку. Скачайте его из предпросмотра. {e}"
    try:
        image=outputs["46"]["images"][0]
        params={k:image[k] for k in ("filename","subfolder","type")}
        async with app.session.get(app.comfy+"/view",params=params) as r:
            r.raise_for_status()
            png=await r.read()
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("ComfyUI не вернул PNG")
        tmp=app.td_staging()/("albedo_"+td["run"]+".png")
        tmp.write_bytes(png)
        td["map"]=tmp.name
        td["pixels"]=int.from_bytes(png[16:20],"big")
        dest=folder/(td["name"]+"_Albedo.png")
        dest.write_bytes(png)
        td["map_path"]=str(dest)
    except Exception as e:
        td["warning"]=td.get("warning","")+f" Не удалось сохранить карту Albedo в папку. {e}"
