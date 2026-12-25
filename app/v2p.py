"""«Промпт по видео»: the outside ComfyUI node Video2Prompt (author byenzinoai) writes a MiniMax H3 prompt for a clip.
The node is not shipped with the program: one button downloads ONE fixed version from the author's page into custom_nodes,
installs its Python libraries and restarts the built-in ComfyUI. The vision model is fetched by the node itself on first use."""
import asyncio
import json
import os
import re
import shutil
import uuid
import zipfile
from pathlib import Path

import aiohttp
from aiohttp import web

import engine
import nodepacks

AUTHOR_URL = "https://github.com/byenzinoai/ComfyUI-Enzino-Video2Prompt"
COMMIT = "a8514a89ff1d75d4c95aa25ca8eca6a1028ff00c"
FOLDER = "ComfyUI-Enzino-Video2Prompt"
CLS = "EnzinoVideo2Prompt"
PACK = {"title": "Video2Prompt", "need": ("transformers", "accelerate", "huggingface_hub", "av")}
MODELS = {"std": {"name": "Qwen3-VL-4B", "folder": "Qwen3-VL-4B-Instruct", "gb": 8.9, "vram": 10},
          "light": {"name": "Qwen3-VL-2B", "folder": "Qwen3-VL-2B-Instruct", "gb": 4.3, "vram": 5}}
VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".gif")


def target_dir(raw, folder):
    """The folder the model will lie in, from what the user chose: the model's own folder, a `models` folder or any other."""
    base = Path(raw)
    if base.name.lower() == folder.lower():
        return base
    if base.name.lower() == "models":
        base = base / "VLM"
    return base / folder


def _files(d):
    return [f for f in d.rglob("*") if f.is_file()] if d.is_dir() else []


def place_model(link, target):
    """The model lies in `target`; `link` (the folder the node looks into, models/VLM/<name>) becomes a Windows junction to it.
    A model that is already somewhere else is moved to the new folder first."""
    import _winapi
    same = lambda x, y: os.path.normcase(os.path.realpath(x)) == os.path.normcase(os.path.realpath(y))
    if os.path.normcase(os.path.abspath(link)) == os.path.normcase(os.path.abspath(target)):   # back to the usual place
        if os.path.isjunction(link):
            old = Path(os.path.realpath(link))
            os.rmdir(link)   # removes the link only, never the files behind it
            if _files(old):
                shutil.move(str(old), str(link))
        return
    if link.is_dir() and same(link, target):
        return
    if os.path.lexists(link):
        old = Path(os.path.realpath(link))
        if _files(old):
            if _files(target):
                raise RuntimeError(f"модель есть сразу в двух папках: {old} и {target}. Удалите лишнюю и нажмите ещё раз")
            if target.is_dir():
                target.rmdir()
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old), str(target))
        if os.path.lexists(link):
            os.rmdir(link)
    target.mkdir(parents=True, exist_ok=True)
    link.parent.mkdir(parents=True, exist_ok=True)
    _winapi.CreateJunction(str(target), str(link))


class V2P:
    def __init__(self, app):
        self.app = app
        self.task = None
        self.step, self.error, self.note = "", "", ""
        self.jobs = {}   # prompt_id -> model key
        self.dl_task, self.installer = None, None
        self.dl = {}   # the model download the page shows: model, done, total, label, state (running / done / error / stopped), error

    async def download_model(self, key, link, dest):
        """Every file of the model into <models>/VLM/<folder>, resumable. config.json goes last: without it the node sees no model."""
        m = MODELS[key]
        try:
            if os.path.normcase(os.path.abspath(link)) != os.path.normcase(os.path.abspath(dest)) or os.path.isjunction(link):
                if _files(link) and not (link.is_dir() and dest.is_dir() and os.path.samefile(link, dest)):
                    self.dl.update(label="Переношу модель в выбранную папку…", moving=True)
                await asyncio.to_thread(place_model, link, dest)
                self.dl.update(moving=False)
            repo = f"https://huggingface.co/Qwen/{m['folder']}"
            api = engine.mirrored(f"https://huggingface.co/api/models/Qwen/{m['folder']}/tree/main")
            async with self.app.session.get(api, proxy=engine.system_proxy(), timeout=aiohttp.ClientTimeout(total=60)) as r:
                if r.status != 200:
                    raise RuntimeError(f"сайт моделей ответил HTTP {r.status}")
                tree = await r.json(content_type=None)
            files = [(f["path"], f["size"]) for f in tree if f.get("type") == "file" and "/" not in f["path"]
                     and f["path"].endswith((".json", ".txt", ".jinja", ".model", ".safetensors"))]
            if not any(n.endswith(".safetensors") for n, _ in files):
                raise RuntimeError("в списке файлов нет самой модели")
            files.sort(key=lambda f: (f[0] == "config.json", f[0].endswith(".safetensors"), f[0]))
            total = sum(s for _, s in files)
            left = total - sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) if dest.is_dir() else total
            if shutil.disk_usage(next(p for p in (dest, *dest.parents) if p.is_dir())).free < left + 1024 ** 3:
                raise RuntimeError(f"мало места на диске, нужно ещё около {left / 1e9:.1f} ГБ")
            before = 0
            for i, (name, size) in enumerate(files, 1):
                async def emit(ev, before=before, i=i, name=name):
                    if ev.get("done") is not None:
                        self.dl.update(done=before + ev["done"], label=f"Файл {i} из {len(files)}: {name}")
                    else:
                        self.dl.update(label=ev.get("label") or name)
                self.installer.emit = emit
                self.dl.update(total=total, done=before, label=f"Файл {i} из {len(files)}: {name}")
                await self.installer.download(f"{repo}/resolve/main/{name}", dest / name, "v2p", name, size)
                if (dest / name).stat().st_size != size:
                    (dest / name).unlink()
                    raise RuntimeError(f"файл {name} скачался не полностью")
                before += size
            self.dl.update(state="done", done=total, label="")
        except (engine.Cancelled, asyncio.CancelledError):
            self.dl.update(state="stopped")
        except Exception as e:
            self.dl.update(state="error", error=str(e) or type(e).__name__)
            self.app.note_error(f"Промпт по видео, скачивание модели: {self.dl['error']}")

    async def h_download(self, req):
        body = await req.json()
        if body.get("stop"):
            if self.installer:
                self.installer.cancelled = True
            return web.json_response({"ok": True})
        if self.dl_task and not self.dl_task.done():
            return web.json_response({"error": "Модель уже скачивается."}, status=409)
        key = "light" if body.get("model") == "light" else "std"
        mdir = await self.models_dir()
        if not mdir:
            return web.json_response({"error": "Не нашлась папка моделей ComfyUI. Сначала нажмите «Установить» (шаг 1)."}, status=400)
        folder = MODELS[key]["folder"]
        link = mdir / "VLM" / folder
        raw = "" if self.app.config.get("engine") == "managed" else str(body.get("dir") or "").strip().strip('"')
        dest = link
        if raw:
            if not Path(raw).is_absolute() or not Path(Path(raw).anchor).is_dir():
                return web.json_response({"error": "Укажите полный путь к папке, например G:\\ModelHub\\Models\\VLM"}, status=400)
            dest = target_dir(raw, folder)
        elif os.path.isjunction(link):
            dest = Path(os.path.realpath(link))
        confirmed=body.get('confirmed_folder')
        if not confirmed or Path(confirmed).resolve()!=dest.resolve():
            return web.json_response({'error':'Папка назначения изменилась. Подтвердите её перед скачиванием: '+str(dest)},status=400)
        if raw:self.app.config.update(v2p_dir=raw)
        if await self.app.comfy_busy() and _files(link) and dest != link:
            return web.json_response({"error": "Сейчас идёт генерация. Дождитесь её окончания и нажмите ещё раз."}, status=409)
        self.installer = engine.Installer(None, self.app.session, None)
        self.dl = {"model": key, "state": "running", "done": 0, "total": int(MODELS[key]["gb"] * 1e9), "label": "Получаю список файлов…", "error": ""}
        self.dl_task = asyncio.create_task(self.download_model(key, link, dest))
        return web.json_response({"ok": True})

    async def node_info(self):
        """(ComfyUI answers, the node's description or None)."""
        try:
            status, res = await self.app.comfy_json("GET", f"/object_info/{CLS}", timeout=aiohttp.ClientTimeout(total=15))
        except Exception:
            return False, None
        return status == 200, (res or {}).get(CLS) if isinstance(res, dict) else None

    @staticmethod
    def choices(info):
        spec = (info or {}).get("input", {}).get("required", {}).get("model") or [[]]
        return spec[0] if isinstance(spec[0], list) else (spec[1] or {}).get("options", [])

    def nodes_dir(self):
        return self.app.dlss_nodes_dir()

    async def discover_nodes(self):
        nodes = self.nodes_dir()
        if nodes or self.app.config.get("engine") == "managed":
            return nodes
        _, nodes = await self.app.comfy_dirs("")
        return nodes

    async def models_dir(self, nodes=None):
        nodes = nodes or await self.discover_nodes()
        if self.app.config.get("engine") == "managed":
            return nodes.parent / "models" if nodes else None
        if nodes and (nodes.parent / "models").is_dir():
            return nodes.parent / "models"
        return (await self.app.comfy_dirs(""))[0]

    async def h_status(self, _req):
        online, info = await self.node_info()
        nodes = await self.discover_nodes()
        folder = nodes / FOLDER if nodes else None
        files = bool(folder and (folder / "__init__.py").is_file())
        mdir = await self.models_dir(nodes)
        models = {}
        for key, m in MODELS.items():
            d = mdir / "VLM" / m["folder"] if mdir else None
            got, whole = 0, False
            if d and d.is_dir():
                found = [f for f in d.rglob("*") if f.is_file()]
                got = sum(f.stat().st_size for f in found)
                whole = (d / "config.json").is_file() and any(f.suffix == ".safetensors" for f in d.iterdir()) \
                    and not any(f.suffix in (".part", ".incomplete") for f in found)
            known = any(c.startswith("✓") and m["name"] in c and "text encoder" not in c for c in self.choices(info))
            models[key] = {"folder": m["folder"], "path": os.path.realpath(d) if d and d.is_dir() else "", "name": m["name"], "gb": m["gb"], "vram": m["vram"], "got_gb": round(got / 1e9, 2),
                           "ready": known or (whole and got >= m["gb"] * 1e9 * 0.93)}
        free = None
        try:
            if mdir:
                free = round(shutil.disk_usage(mdir).free / 1e9)
        except OSError:
            pass
        return web.json_response({
            "online": online, "node": bool(info), "files": files, "managed": self.app.config.get("engine") == "managed",
            "folder": str(folder) if folder else "", "models_folder": str(mdir / "VLM") if mdir else "", "free_gb": free,
            "installing": bool(self.task and not self.task.done()), "step": self.step, "error": self.error, "note": self.note,
            "models": models, "dl": self.dl, "dir": self.app.config.get("v2p_dir") or (str(mdir / "VLM") if mdir else ""), "url": AUTHOR_URL})

    async def h_install(self, req):
        if self.task and not self.task.done():
            return web.json_response({"ok": True})
        try:
            body = await req.json()
        except Exception:
            body = {}
        raw = str(body.get("dir") or "").strip().strip('"')
        if raw and self.app.config.get("engine") != "managed":
            base = Path(raw)
            if not any(c.is_dir() for c in (base / "custom_nodes", base / "ComfyUI" / "custom_nodes")):
                return web.json_response({"error": "В этой папке нет custom_nodes. Укажите папку вашего ComfyUI.", "need_dir": True}, status=400)
            self.app.config.update(own_comfy_dir=raw)
        nodes = await self.discover_nodes()
        if not nodes:
            return web.json_response({"error": "Не нашлась папка custom_nodes вашего ComfyUI. Укажите папку ComfyUI.", "need_dir": True}, status=400)
        if await self.app.comfy_busy():
            return web.json_response({"error": "Сейчас идёт генерация. Дождитесь её окончания и нажмите ещё раз."}, status=409)
        self.step, self.error, self.note = "Готовлюсь…", "", ""
        self.task = asyncio.create_task(self.install(nodes))
        return web.json_response({"ok": True})

    async def install(self, nodes):
        try:
            target = nodes / FOLDER
            if not (target / "__init__.py").is_file():
                await self.download(nodes, target)
            py, env = await self.app.comfy_python(nodes)
            if not py:
                raise RuntimeError(f"Файлы лежат в {target}, но не найден Python вашего ComfyUI. Запустите ваш ComfyUI и нажмите «Установить» ещё раз.")

            async def say(label, done=None, total=None):
                self.step = label
            managed = self.app.config.get("engine") == "managed"
            if managed and self.app.process:   # libraries cannot be replaced while ComfyUI holds them
                self.step = "Останавливаю ComfyUI…"
                await asyncio.to_thread(self.app.process.stop)
            try:
                await nodepacks.install_libs(PACK, target, py, env, say)
            finally:
                if managed:
                    self.step = "Перезапускаю ComfyUI…"
                    self.app.start_managed()
                    await self.app.watch_start()
            if not managed:
                self.note = "Установлено. Теперь закройте ваш ComfyUI и запустите его снова."
            self.step = ""
        except Exception as e:
            self.error, self.step = str(e) or type(e).__name__, ""
            self.app.note_error(f"Промпт по видео, установка: {self.error}")

    async def download(self, nodes, target):
        if target.exists():
            raise RuntimeError(f"Папка уже есть, но в ней нет файлов узла: {target}. Удалите её и нажмите «Установить» ещё раз.")
        self.step = "Скачиваю узел со страницы автора…"
        work = nodes.parent / f"h3s_v2p_{uuid.uuid4().hex[:6]}"
        work.mkdir(parents=True)
        try:
            data = None
            for url in (f"{AUTHOR_URL}/archive/{COMMIT}.zip",
                        f"https://codeload.github.com/byenzinoai/{FOLDER}/zip/{COMMIT}"):
                try:
                    async with self.app.session.get(url, timeout=aiohttp.ClientTimeout(total=180)) as r:
                        if r.status == 200:
                            data = await r.read()
                            break
                except Exception:
                    continue
            if not data:
                raise RuntimeError("Не удалось скачать узел с GitHub. Проверьте интернет (иногда мешает или помогает VPN) и нажмите «Установить» ещё раз.")

            def unpack():
                zpath = work / "node.zip"
                zpath.write_bytes(data)
                files = (work / "files").resolve()
                files.mkdir()
                with zipfile.ZipFile(zpath) as z:
                    for n in z.namelist():
                        if files not in (files / n).resolve().parents:
                            raise RuntimeError("В архиве странный путь: " + n)
                    z.extractall(files)
                top = next((d for d in files.iterdir() if (d / "__init__.py").is_file()), None)
                if not top:
                    raise RuntimeError("В скачанном архиве нет файлов узла.")
                top.rename(target)
            await asyncio.to_thread(unpack)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    async def h_run(self, req):
        if self.app.rh():
            raise web.HTTPBadRequest(text="Этот раздел не работает через RunningHub: выключите его в настройках, нужен ComfyUI на этом компьютере.")
        form, video = {}, None
        async for field in await req.multipart():
            if field.name == "video" and field.filename:
                if Path(field.filename).suffix.lower() not in VIDEO_EXT:
                    raise web.HTTPBadRequest(text="Нужен видеофайл: mp4, mov, webm, mkv, avi, m4v или gif.")
                video = await self.app.upload_input(field)
            else:
                form[field.name] = await field.text()
        if not video and re.fullmatch(r"h3studio/h3s_[0-9a-f]+\.\w+", form.get("uploaded", "")):
            video = form["uploaded"]   # the next part of the same clip: it is already uploaded
        try:
            start, end = float(form.get("start") or 0), float(form.get("end") or 0)
        except ValueError:
            start = end = 0.0
        if not video:
            raise web.HTTPBadRequest(text="Загрузите видео")
        online, info = await self.node_info()
        if not online:
            raise web.HTTPBadGateway(text="ComfyUI не отвечает. Запустите его и повторите.")
        if not info:
            raise web.HTTPBadRequest(text="Узел Video2Prompt ещё не загружен. Нажмите «Установить», а если уже ставили, перезапустите ComfyUI.")
        key = "light" if form.get("model") == "light" else "std"
        choices = self.choices(info)
        if self.dl.get("state") == "running" and self.dl.get("model") == key:
            raise web.HTTPBadRequest(text="Модель ещё скачивается. Дождитесь окончания.")
        name = MODELS[key]["name"]
        model = next((c for c in choices if name in c and "text encoder" not in c), None)
        if not model:
            raise web.HTTPBadRequest(text=f"Узел не предлагает модель {name}.")
        graph = {"1": {"class_type": CLS, "inputs": {
            "video": video, "model": model, "format": "H3 official",
            "mode": "Motion only" if form.get("mode") == "motion" else "Faithful",
            "length": "Short" if form.get("length") == "short" else "Detailed", "long_clip": "Window" if end > start >= 0 else "Fit into 15 s",
            "window_start": start if end > start >= 0 else 0.0, "window_end": end if end > start >= 0 else 0.0, "frames": "24" if form.get("part") == "0" else "16",   # a whole long clip in one prompt needs more frames
            "detail": "Fine (768 px)" if form.get("speed") == "precise" else "Balanced (512 px)",
            "sound": form.get("sound", "1") != "0", "keep_model_loaded": False, "notes": form.get("notes", "")[:600]}}}
        await self.app.stop_llm()   # the agent's model and this one do not fit in video memory together
        if not await self.app.comfy_busy():
            try:
                await self.app.comfy_json("POST", "/free", json={"unload_models": True, "free_memory": True})
            except Exception:
                pass
        status, res = await self.app.comfy_json("POST", "/prompt", json={"prompt": graph})
        if status != 200:
            detail = str(res)[:600]
            self.app.note_error(f"Промпт по видео: {detail}")
            raise web.HTTPBadRequest(text="ComfyUI не принял задание: " + detail)
        pid = res["prompt_id"]
        self.jobs[pid] = key
        return web.json_response({"prompt_id": pid, "video": video})

    async def h_last_get(self, _req):
        try:
            return web.json_response(json.loads(self.last_file().read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return web.json_response({})

    async def h_last_save(self, req):
        """The page's prompts, notes and choices: they must survive closing and updating the program."""
        body = await req.json()
        if not isinstance(body, dict) or len(json.dumps(body)) > 400_000:
            raise web.HTTPBadRequest(text="Слишком большие данные")
        f = self.last_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, f)
        return web.json_response({"ok": True})

    def last_file(self):
        return Path(self.data_dir) / "v2p_last.json"

    async def h_stop(self, req):
        """Takes our job out of the queue, or interrupts it when it is the running one (never somebody else's job)."""
        pid = (await req.json()).get("id", "")
        if pid not in self.jobs:
            return web.json_response({"ok": True})
        await self.app.comfy_json("POST", "/queue", json={"delete": [pid]})
        status, q = await self.app.comfy_json("GET", "/queue")
        if status == 200 and any(len(x) > 1 and x[1] == pid for x in q.get("queue_running", [])):
            await self.app.comfy_json("POST", "/interrupt", json={"prompt_id": pid})
        return web.json_response({"ok": True})

    async def h_result(self, req):
        pid = req.query.get("id", "")
        if pid not in self.jobs:
            return web.json_response({"state": "error", "error": "Задание не найдено. Запустите ещё раз."})
        try:
            status, hist = await self.app.comfy_json("GET", f"/history/{pid}", timeout=aiohttp.ClientTimeout(total=15))
        except Exception:
            return web.json_response({"state": "running"})
        item = (hist or {}).get(pid) if status == 200 and isinstance(hist, dict) else None
        if not item:
            if not await self.app.comfy_busy():   # not in the queue and not in the history: stopped or ComfyUI restarted
                status, hist = await self.app.comfy_json("GET", f"/history/{pid}")
                if not (isinstance(hist, dict) and pid in hist):
                    return web.json_response({"state": "error", "error": "Задание прервано. Запустите ещё раз."})
            return web.json_response({"state": "running"})
        text = ((item.get("outputs") or {}).get("1") or {}).get("text")
        if text:
            return web.json_response({"state": "done", "prompt": text[0] if isinstance(text, list) else str(text)})
        msg = next((m[1].get("exception_message") for m in (item.get("status") or {}).get("messages", [])
                    if m and m[0] == "execution_error"), "") or "Узел не вернул промпт."
        self.app.note_error(f"Промпт по видео: {msg}")
        if "out of memory" in msg.lower():
            msg = "Не хватило видеопамяти. Выберите облегчённую модель, закройте другие программы и повторите.\n\n" + msg[:300]
        return web.json_response({"state": "error", "error": msg[:900]})

    async def h_open(self, req):
        """Opens the author's page or the folder the node / the models are in (fixed places, the request only chooses which)."""
        what = (await req.json()).get("what")
        if what == "author":
            import webbrowser
            webbrowser.open(AUTHOR_URL)
            return web.json_response({"ok": True})
        d = await self.discover_nodes() if what == "node" else await self.models_dir()
        if d and what != "node":
            d = d / "VLM" if (d / "VLM").is_dir() else d
        if not d or not d.is_dir():
            return web.json_response({"error": "Папка ещё не создана."}, status=404)
        import os
        os.startfile(str(d))
        return web.json_response({"ok": True})


def routes(app, data_dir):
    v = V2P(app)
    v.data_dir = data_dir
    return [web.get("/api/v2p/status", v.h_status), web.post("/api/v2p/download", v.h_download), web.post("/api/v2p/install", v.h_install),
            web.post("/api/v2p/run", v.h_run), web.get("/api/v2p/result", v.h_result), web.post("/api/v2p/stop", v.h_stop), web.get("/api/v2p/last", v.h_last_get), web.post("/api/v2p/last", v.h_last_save),
            web.post("/api/v2p/open", v.h_open)]
