"""MOSS-Image (OpenMOSS, Apache 2.0; ComfyUI build Comfy-Org/MOSS-Image): a picture by text and an edit by text with the Edit LoRA.

The graphs follow the Comfy-Org templates the author saved in Workflow/Moss_image_t2i.json and Workflow/Moss_image_edit.json.
Every setting that changes the quality comes from the form: CFG, steps, sampler, scheduler, negative prompt,
Skip Layer Guidance, the prompt enhancer (text to picture), the size and the strength of the Edit LoRA (edit).
"""

import math
import re

from moss_prompts import MOSS_ENHANCER_PROMPT

# the authors recommend 1, 1.5 or 2 megapixels; the model also works up to 4 MP (2K)
MP = {"1": 1.0, "1.5": 1.5, "2": 2.0, "4": 4.0}
EDIT_MP = {"1": 1.0, "1.5": 1.5, "2": 2.0}
NEGATIVE = "nsfw, worst quality, bad anatomy, watermark, jpeg artifact"
# the values of the two workflows
DEFAULTS = {
    "t2i": {"cfg": 2.5, "steps": 25, "sampler": "er_sde", "scheduler": "simple", "slg": False, "enhance": True, "mp": 1.0},
    "edit": {"cfg": 4.0, "steps": 30, "sampler": "euler", "scheduler": "normal", "slg": True, "lora": 1.0, "mp": 1.0},
}
NAME_RE = re.compile(r"[A-Za-z0-9_+\-.]{1,60}")


def r16(v):
    return max(256, int(math.floor(v / 16 + 0.5)) * 16)


def size(aspect, megapixels):
    """Width and height (multiples of 16) of the aspect ratio and the area in megapixels."""
    try:
        aw, ah = (float(x) for x in str(aspect).split(":"))
        assert aw > 0 and ah > 0
    except (ValueError, AssertionError):
        aw, ah = 1.0, 1.0
    px = megapixels * 1_000_000
    return r16(math.sqrt(px * aw / ah)), r16(math.sqrt(px * ah / aw))


def options(form, kind):
    """The settings of the form (fields «moss_…»), checked; anything not given keeps the value of the workflow."""
    o = dict(DEFAULTS[kind])

    def num(key, lo, hi, cast):
        try:
            return max(lo, min(hi, cast(float(form.get("moss_" + key)))))
        except (TypeError, ValueError):
            return None

    for key, lo, hi, cast in (("cfg", 0.0, 20.0, float), ("steps", 1, 100, int), ("lora", 0.0, 2.0, float)):
        v = num(key, lo, hi, cast)
        if v is not None and key in o:
            o[key] = v
    for key in ("sampler", "scheduler"):
        v = str(form.get("moss_" + key) or "").strip()
        if v:
            if not NAME_RE.fullmatch(v):
                raise ValueError("Неизвестный сэмплер или планировщик")
            o[key] = v
    for key in ("slg", "enhance"):
        v = form.get("moss_" + key)
        if v in ("0", "1") and key in o:
            o[key] = v == "1"
    neg = form.get("moss_negative")
    o["negative"] = NEGATIVE if neg is None else str(neg).strip()[:1000]
    o["mp"] = (EDIT_MP if kind == "edit" else MP).get(str(form.get("moss_mp", "1")), 1.0)
    return o


def _loaders(m):
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": m["moss_unet"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": m["moss_clip"], "type": "moss_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": m["moss_vae"]}},
    }


def _slg(model, end):
    # layer 22 is the one the authors recommend (0-indexed); the t2i workflow guides the first half, the edit one all the way
    return {"class_type": "SkipLayerGuidanceDiTSimple", "inputs": {
        "double_layers": "", "single_layers": "22", "start_percent": 0, "end_percent": end, "model": model}}


def t2i_graph(m, prompt, width, height, seed, o):
    g = _loaders(m)
    stages = {"1": "load", "2": "load", "3": "load"}
    model = ["1", 0]
    if o["slg"]:
        g["4"] = _slg(model, 0.5)
        model = ["4", 0]
        stages["4"] = "load"
    text = prompt
    if o["enhance"]:   # the text encoder (Qwen 3.5 9B) rewrites the request into a full English caption first
        g["11"] = {"class_type": "PrimitiveStringMultiline", "inputs": {"value": MOSS_ENHANCER_PROMPT}}
        g["12"] = {"class_type": "TextGenerateV2", "inputs": {
            "clip": ["2", 0], "prompt": prompt, "max_length": 4096, "sampling_mode": "on",
            "sampling_mode.temperature": 0.7, "sampling_mode.top_k": 64, "sampling_mode.top_p": 0.95, "sampling_mode.min_p": 0.05,
            "sampling_mode.repetition_penalty": 1, "sampling_mode.presence_penalty": 0, "sampling_mode.seed": seed,
            "thinking": False, "use_default_template": True, "mtp": "auto", "system_prompt": ["11", 0]}}
        text = ["12", 0]
        stages.update({"11": "encode", "12": "encode"})
    g.update({
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": text, "clip": ["2", 0]}},
        "6": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": o["negative"], "clip": ["2", 0]}},
        "8": {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": o["steps"], "cfg": o["cfg"], "sampler_name": o["sampler"], "scheduler": o["scheduler"], "denoise": 1,
            "model": model, "positive": ["5", 0], "negative": ["7", 0], "latent_image": ["6", 0]}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"filename_prefix": "H3Workspace/moss", "images": ["9", 0]}},
    })
    stages.update({"5": "encode", "6": "encode", "7": "encode", "8": "sample", "9": "decode", "10": "save"})
    return g, stages


def edit_graph(m, prompt, image, seed, o, size=None, extras=()):
    """Edit with up to four references. The first image sets the default output shape."""
    g = _loaders(m)
    g["4"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"lora_name": m["moss_edit_lora"], "strength_model": o["lora"], "model": ["1", 0]}}
    model = ["4", 0]
    stages = {"1": "load", "2": "load", "3": "load", "4": "load"}
    if o["slg"]:
        g["5"] = _slg(model, 1.0)
        model = ["5", 0]
        stages["5"] = "load"

    references = [["7", 0]]
    for index, name in enumerate(list(extras)[:3], 1):
        load, scale = str(18 + index * 2), str(19 + index * 2)
        g[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g[scale] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": [load, 0], "upscale_method": "lanczos", "megapixels": min(o["mp"], 1.0), "resolution_steps": 16}}
        stages[load], stages[scale] = "load", "encode"
        references.append([scale, 0])

    def enc(text):
        return {"class_type": "TextEncodeMOSSImageEdit", "inputs": {
            "prompt": text, "edit_format": "Moss-Image-Edit", "image_strength": 1, "clip": ["2", 0],
            "vae": ["3", 0], **{f"images.image_{i}": ref for i, ref in enumerate(references)}}}

    g.update({
        "6": {"class_type": "LoadImage", "inputs": {"image": image}},
        "7": {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "upscale_method": "lanczos", "megapixels": o["mp"], "resolution_steps": 16, "image": ["6", 0]}},
        "8": {"class_type": "GetImageSize", "inputs": {"image": ["7", 0]}},
        "9": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": ["8", 0], "height": ["8", 1], "batch_size": 1}},
        "10": enc(prompt),
        "11": enc(o["negative"]),
        "12": {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": o["steps"], "cfg": o["cfg"], "sampler_name": o["sampler"], "scheduler": o["scheduler"], "denoise": 1,
            "model": model, "positive": ["10", 0], "negative": ["11", 0], "latent_image": ["9", 0]}},
        "13": {"class_type": "VAEDecode", "inputs": {"samples": ["12", 0], "vae": ["3", 0]}},
        "14": {"class_type": "SaveImage", "inputs": {"filename_prefix": "H3Workspace/moss_edit", "images": ["13", 0]}},
    })
    stages.update({k: "encode" for k in ("6", "7", "8", "9", "10", "11")})
    if size:
        g["9"]["inputs"].update(width=size[0], height=size[1])
    stages.update({"12": "sample", "13": "decode", "14": "save"})
    return g, stages


def story_options(form, has_references):
    """Keep the storyboard prompt verbatim when using text-only generation."""
    if has_references:
        return options(form, "edit")
    return options({**form, "moss_enhance": "0"}, "t2i")


def frames_graph(models, prompts, image, seed, options, size, line, extras=()):
    """Render every shot with the same reference, then assemble a contact sheet."""
    from workflows import _glue

    graph, stages, titles, decoded = {}, {}, {}, []
    for index, prompt in enumerate(prompts):
        frame_seed = (seed + index) % (2 ** 64)
        if image:
            frame, frame_stages = edit_graph(models, prompt, image, frame_seed, options, size, extras)
            varying, decode, save = ("10", "12", "13", "14"), "13", "14"
        else:
            frame, frame_stages = t2i_graph(models, prompt, *size, frame_seed, {**options, "enhance": False})
            varying, decode, save = ("5", "8", "9", "10"), "9", "10"
        ids = {key: str(1000 + index * 30 + int(key)) if key in varying else key for key in frame}
        for key, node in frame.items():
            if ids[key] in graph:
                continue
            for field, value in node["inputs"].items():
                if isinstance(value, list) and len(value) == 2 and str(value[0]) in ids:
                    node["inputs"][field] = [ids[str(value[0])], value[1]]
            graph[ids[key]] = node
            stages[ids[key]] = frame_stages[key]
        decoded.append([ids[decode], 0])
        titles[ids[save]] = f"Кадр {index + 1}"
    _glue(graph, stages, titles, decoded, line)
    return graph, stages, titles
