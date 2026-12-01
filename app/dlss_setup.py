"""DLSS 5: setting up the outside node with plain steps. The node (author OreX, github.com/orex2121) is not shipped with the program:
one button downloads ONE fixed version from the author's page into custom_nodes. The NVIDIA file nvngx_dlssnr.dll the user downloads
himself (the author's link); the program only puts the chosen file into the node's `runtime` folder."""
import asyncio
import os
import shutil
import uuid
import zipfile
from pathlib import Path

import aiohttp
from aiohttp import web

AUTHOR_URL = "https://github.com/orex2121/ComfyUI-DLSS5-orex"
COMMIT = "390b5edd2baac8e76af6aae789e202658cefd145"
FOLDER = "ComfyUI-DLSS5-orex"
DLL = "nvngx_dlssnr.dll"
NEEDED = ("__init__.py", "bridge/bin/dlss5nr_bridge.dll", "runtime/caller/nvngx.dll_comfy.dll")


def unpack(data, work, target):
    zpath = work / "node.zip"
    zpath.write_bytes(data)
    files = (work / "files").resolve()
    files.mkdir()
    with zipfile.ZipFile(zpath) as z:
        for n in z.namelist():
            if files not in (files / n).resolve().parents:
                raise RuntimeError("В архиве странный путь: " + n)
        z.extractall(files)
    top = next((d for d in files.iterdir() if all((d / f).is_file() for f in NEEDED)), None)
    if not top:
        raise RuntimeError("В скачанном архиве не хватает файлов узла: автор изменил его. Напишите разработчику программы.")
    top.rename(target)


class DlssSetup:
    def __init__(self, app):
        self.app, self.lock = app, asyncio.Lock()

    def folder(self, raw):
        """custom_nodes of the ComfyUI in use; `raw`: the ComfyUI folder the user typed (kept for next time)."""
        raw = str(raw or "").strip().strip('"')
        if raw and self.app.config.get("engine") != "managed":
            base = Path(raw)
            if base.name.lower() == "custom_nodes":
                base = base.parent
            if not any(c.is_dir() for c in (base / "custom_nodes", base / "ComfyUI" / "custom_nodes")):
                raise web.HTTPBadRequest(text="В этой папке нет custom_nodes. Укажите папку вашего ComfyUI.")
            self.app.config.update(own_comfy_dir=str(base))
        nd = self.app.dlss_nodes_dir()
        if not nd:
            raise web.HTTPBadRequest(text="Сначала укажите папку вашего ComfyUI (кнопка «Обзор»).")
        return nd

    async def h_install(self, req):
        body = await req.json()
        nd = self.folder(body.get("dir"))
        async with self.lock:
            target = nd / FOLDER
            if (target / "__init__.py").is_file():
                return web.json_response({"ok": True})
            if target.exists() and any(f.is_file() and f.name != DLL for f in target.rglob("*")):
                raise web.HTTPBadRequest(text=f"Папка уже есть, но в ней не те файлы: {target}. Переименуйте или удалите её и нажмите ещё раз.")
            work = nd.parent / f"h3s_dlss_{uuid.uuid4().hex[:6]}"
            work.mkdir(parents=True)
            try:
                data = None
                for url in (f"{AUTHOR_URL}/archive/{COMMIT}.zip", f"https://codeload.github.com/orex2121/{FOLDER}/zip/{COMMIT}"):
                    try:
                        async with self.app.session.get(url, timeout=aiohttp.ClientTimeout(total=180)) as r:
                            if r.status == 200:
                                data = await r.read()
                                break
                    except Exception:
                        continue
                if not data:
                    raise web.HTTPBadGateway(text="Не удалось скачать узел с GitHub. Проверьте интернет (иногда мешает или помогает VPN) и нажмите ещё раз.")
                try:
                    keep = target / "runtime" / DLL
                    if keep.is_file():   # the NVIDIA file put there earlier stays
                        shutil.move(str(keep), str(work / DLL))
                    if target.exists():
                        shutil.rmtree(target)
                    await asyncio.to_thread(unpack, data, work, target)
                    if (work / DLL).is_file():
                        shutil.move(str(work / DLL), str(target / "runtime" / DLL))
                except (OSError, RuntimeError, zipfile.BadZipFile) as e:
                    raise web.HTTPBadRequest(text=f"Не удалось установить узел: {e}")
            finally:
                shutil.rmtree(work, ignore_errors=True)
        return web.json_response({"ok": True})

    async def h_dll(self, req):
        """The NVIDIA file the user chose on his computer goes into the node's runtime folder."""
        nd = self.folder("")
        pack = nd / FOLDER
        if not (pack / "__init__.py").is_file():
            raise web.HTTPBadRequest(text="Сначала выполните шаг 1: установите узел.")
        async for part in await req.multipart():
            if part.name != "file":
                continue
            name = (part.filename or "").lower()
            if not (name.startswith("nvngx_dlssnr") and name.endswith(".dll")):
                raise web.HTTPBadRequest(text=f"Нужен файл с названием {DLL}. Выбран другой: {part.filename}")
            (pack / "runtime").mkdir(exist_ok=True)
            tmp = pack / "runtime" / (DLL + ".part")
            size = 0
            try:
                with open(tmp, "wb") as f:
                    while chunk := await part.read_chunk(1 << 20):
                        size += len(chunk)
                        if size > 280 * 1024 * 1024:
                            raise web.HTTPBadRequest(text="Файл слишком большой: это не тот файл.")
                        f.write(chunk)
                with open(tmp, "rb") as f:
                    head = f.read(2)
                if head != b"MZ" or size < 1024 * 1024:
                    raise web.HTTPBadRequest(text="Это не тот файл или он скачался не полностью. Скачайте его заново.")
                os.replace(tmp, pack / "runtime" / DLL)
            finally:
                tmp.unlink(missing_ok=True)
            return web.json_response({"ok": True})
        raise web.HTTPBadRequest(text="Файл не получен")


def routes(app):
    d = DlssSetup(app)
    return [web.post("/api/dlss_install", d.h_install), web.post("/api/dlss_dll", d.h_dll)]
