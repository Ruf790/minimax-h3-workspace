"""The user's own ComfyUI workflow (the ordinary file or the API format): what to show in the simple form and what is missing.

Works only from the workflow itself and ComfyUI's /object_info, so it knows nothing about H3.
"""
import copy
import re

import wfconvert

MEDIA = {  # (node class, input) -> kind of file the input takes
    ("LoadImage", "image"): "image", ("LoadImageMask", "image"): "image", ("LoadImageOutput", "image"): "image",
    ("LoadAudio", "audio"): "audio", ("VHS_LoadAudioUpload", "audio"): "audio",
    ("VHS_LoadVideo", "video"): "video", ("LoadVideo", "file"): "video",
}
OUTPUTS_VIDEO = {"SaveVideo", "VHS_VideoCombine", "SaveAnimatedWEBP", "SaveAnimatedPNG", "SaveWEBM"}
PROMPT_NAMES = {"text", "prompt", "positive_prompt", "negative_prompt", "text_g", "text_l", "caption"}
SIZE_NAMES = {"width", "height"}
LENGTH_NAMES = {"length", "frames", "num_frames", "frame_count", "video_length", "duration", "seconds", "frame_rate_length"}


def is_link(v):
    return isinstance(v, list) and len(v) == 2 and isinstance(v[0], (str, int)) and isinstance(v[1], int)


def validate_api(graph):
    if wfconvert.is_ui(graph):
        if not any(isinstance(n, dict) and n.get("type") for n in graph["nodes"]):
            raise ValueError("В этом workflow нет ни одной ноды.")
        return
    if not isinstance(graph, dict) or not graph:
        raise ValueError("Файл не похож на workflow ComfyUI.")
    for node in graph.values():
        if not isinstance(node, dict) or not isinstance(node.get("class_type"), str) or not isinstance(node.get("inputs"), dict):
            raise ValueError("Файл не похож на workflow в формате API (меню «Workflow» → «Export (API)»).")


def spec(info, name):
    """Widget description of one input from /object_info, or None when the node does not list it."""
    for section in ("required", "optional"):
        entry = ((info.get("input") or {}).get(section) or {}).get(name)
        if not entry:
            continue
        typ = entry[0]
        opts = entry[1] if len(entry) > 1 and isinstance(entry[1], dict) else {}
        if isinstance(typ, list):
            return {"kind": "combo", "options": typ}
        if typ == "COMBO":
            return {"kind": "combo", "options": opts.get("options") or []}
        if typ in ("INT", "FLOAT"):
            return {"kind": typ.lower(), "min": opts.get("min"), "max": opts.get("max"), "step": opts.get("step")}
        if typ == "STRING":
            return {"kind": "string", "multiline": bool(opts.get("multiline"))}
        if typ == "BOOLEAN":
            return {"kind": "bool"}
        return {"kind": "link"}
    return None


def infer(value):
    if isinstance(value, bool):
        return {"kind": "bool"}
    if isinstance(value, int):
        return {"kind": "int"}
    if isinstance(value, float):
        return {"kind": "float"}
    return {"kind": "string", "multiline": isinstance(value, str) and len(value) > 60}


def basename(name):
    return str(name).replace("\\", "/").split("/")[-1]


RATIO = re.compile(r"\d{1,2}(\.\d+)?\s*[:/]\s*\d{1,2}(\.\d+)?|\d{3,4}\s*[x×]\s*\d{3,4}", re.I)
SYSTEM_TEXT = re.compile(r"system|rewrit|системн|переписыв|инструкц", re.I)
SIZE_WORDS = re.compile(r"megapix|^mp$|resolution|scale_by|upscale_by|^scale$|longest|shortest|target_size|max_size|side_length", re.I)


def role_of(cls, name, title, sp, negative):
    """What this field is for: prompt / negative / media / aspect / size / length / steps / cfg / seed / toggle / param / other."""
    if (cls, name) in MEDIA:
        return "media"
    label = name
    if cls.startswith("Primitive") and name == "value":  # primitives are named by their title
        label = re.sub(r"[^a-z]+", "_", title.lower()).strip("_") if re.search(r"[a-z]", title.lower()) else title.lower()
    low, t = label.lower(), title.lower()
    kind = sp["kind"]
    if kind == "string":
        texty = name in PROMPT_NAMES or "prompt" in low or cls.startswith("CLIPTextEncode") or "prompt" in t or "промпт" in t
        if texty and not SYSTEM_TEXT.search(name + " " + title):
            return "negative" if negative or "negative" in low or "negative" in t or "негатив" in t else "prompt"
        if cls.startswith("Primitive") and not SYSTEM_TEXT.search(title) and len(str(sp.get("value", ""))) < 80:
            return "param"
        return "other"
    if kind == "combo":
        opts = [str(o) for o in sp.get("options") or []]
        if sum(1 for o in opts if RATIO.search(o)) >= 2 or re.search(r"aspect|ratio|orientation", low):
            return "aspect"
        return "other"
    if kind == "bool":
        return "toggle" if cls.startswith("Primitive") else "other"
    if kind in ("int", "float"):
        if "seed" in low:
            return "seed"
        if low in SIZE_NAMES or low in ("w", "h") or SIZE_WORDS.search(low):
            return "size"
        if low in LENGTH_NAMES or re.fullmatch(r"(video_)?(length|frames|duration|seconds)", low) or "секунд" in t or "длин" in t:
            return "length"
        if low in ("steps", "step_count"):
            return "steps"
        if low in ("cfg", "guidance", "cfg_scale"):
            return "cfg"
        if cls.startswith("Primitive"):
            return "param"
    return "other"


def analyze(graph, infos):
    """infos: class name -> its /object_info entry (absent when ComfyUI does not know the class)."""
    negatives = {str(v[0]) for n in graph.values() for k, v in n["inputs"].items() if k.startswith("negative") and is_link(v)}
    widgets, missing_nodes, notes = [], [], []
    for nid, node in graph.items():
        cls = node["class_type"]
        title = str((node.get("_meta") or {}).get("title") or cls)
        info = infos.get(cls)
        if info is None:
            missing_nodes.append({"id": nid, "cls": cls, "title": title})
            continue
        if re.search(r"upscal|upsampl", cls, re.I):
            notes.append(f"Есть апскейл: «{title}». Он сработает как в ComfyUI, его модели проверены ниже.")
        for name, value in node["inputs"].items():
            if is_link(value):
                continue
            sp = spec(info, name) or infer(value)
            if sp["kind"] == "link":
                continue
            if sp["kind"] == "combo":  # the form compares and shows these as text; numbers and true/false come back through coerce()
                sp = dict(sp, options=[o if isinstance(o, str) else str(o) for o in sp["options"]])
                value = value if isinstance(value, str) else str(value)
            role = role_of(cls, name, title, sp, nid in negatives)
            w = {"key": f"{nid}.{name}", "node": nid, "title": title, "cls": cls, "name": name, "value": value,
                 "role": role, **sp}
            if role == "media":
                w["mkind"] = MEDIA[(cls, name)]
                w["has_default"] = value in (sp.get("options") or [])
            elif sp["kind"] == "combo" and value not in sp["options"]:
                w["missing"] = True
                same = [o for o in sp["options"] if basename(o) == basename(value)]
                w["suggest"] = same[0] if len(same) == 1 else ""
            if role == "media":
                w.pop("options", None)
            widgets.append(w)
    outputs = [n["class_type"] for n in graph.values() if n["class_type"] in OUTPUTS_VIDEO]
    if not outputs and not any(n["class_type"] == "SaveImage" for n in graph.values()):
        notes.append("В этом workflow нет узла сохранения (видео или изображения): результат не попадёт в Библиотеку.")
    return {"widgets": widgets, "missing_nodes": missing_nodes, "notes": notes}


def stage_map(graph):
    """node id -> progress stage used by the app's progress line."""
    depth = {}

    def dep(nid, seen=()):
        if nid in depth:
            return depth[nid]
        if nid in seen or nid not in graph:
            return 0
        d = 0
        for v in graph[nid]["inputs"].values():
            if is_link(v):
                d = max(d, dep(str(v[0]), seen + (nid,)) + 1)
        depth[nid] = d
        return d

    samplers = []
    stages = {}
    for nid, node in graph.items():
        c = node["class_type"]
        low = c.lower()
        if "sampler" in low and "select" not in low:
            samplers.append((dep(nid), nid))
        elif "decode" in low:
            stages[nid] = "decode"
        elif re.search(r"upscal|upsampl", low):
            stages[nid] = "upscale"
        elif c in OUTPUTS_VIDEO or low.startswith("save") or "videocombine" in low:
            stages[nid] = "save"
        elif (low.endswith("loader") or low.startswith("load")) and (c, "image") not in MEDIA and not c.startswith("LoadAudio"):
            stages[nid] = "load"
        else:
            stages[nid] = "encode"
    for i, (_, nid) in enumerate(sorted(samplers)):
        stages[nid] = "sample" if i == 0 else "sample2"
    return stages


# ---------- the ordinary workflow file ----------

FILE_NAME = re.compile(r"\.(safetensors|sft|gguf|ckpt|pth?|bin|onnx)$", re.I)
KINDS = {"INT": "int", "FLOAT": "float", "BOOLEAN": "bool", "STRING": "string", "COMBO": "combo", "COMFY_DYNAMICCOMBO_V3": "combo"}
TECHNICAL = {"filename_prefix", "control_after_generate"}


def ui_kind(typ, opts, value):
    """The field a widget needs in the form, None for widgets a simple form cannot show."""
    if typ not in KINDS:
        return infer(value) if typ == "*" and value is not None and not isinstance(value, (list, dict)) else None
    kind = KINDS[typ]
    if kind == "combo":
        options = opts.get("options") or []
        return {"kind": "combo", "options": [str(o["key"] if isinstance(o, dict) else o) for o in options]}
    if kind in ("int", "float"):
        return {"kind": kind, "min": opts.get("min"), "max": opts.get("max"), "step": opts.get("step")}
    if kind == "string":
        return {"kind": kind, "multiline": bool(opts.get("multiline")) or isinstance(value, str) and ("\n" in value or len(value) > 80)}
    return {"kind": kind}


def ui_field(key, node, title, cls, name, typ, opts, value, label=""):
    sp = ui_kind(typ, opts, value)
    if sp is None:
        return None
    if sp["kind"] == "combo":
        value = value if isinstance(value, str) else str(value)
    w = {"key": key, "node": node, "title": title, "cls": cls, "name": name, "value": value, "label": label or name, **sp}
    w["file"] = sp["kind"] in ("combo", "string") and bool(FILE_NAME.search(str(value)) or any(FILE_NAME.search(o) for o in sp.get("options", [])[:3]))
    if sp["kind"] == "combo" and value not in sp["options"]:
        same = [o for o in sp["options"] if basename(o) == basename(value)]
        w["missing"], w["suggest"] = True, same[0] if len(same) == 1 else ""
    return w


def analyze_ui(workflow, infos):
    """The form of an ordinary workflow file. A block with its settings brought out (a subgraph) becomes the form as its author
    laid it out; what is inside stays inside. Files the workflow can take come with the switch of their node."""
    conv = wfconvert.Converter(workflow, infos)
    root = conv.root
    graph = conv.convert()
    negatives = {str(v[0]) for n in graph.values() for k, v in n["inputs"].items() if k.startswith("negative") and is_link(v)}
    widgets, notes = [], []
    panels = []
    for node in root.nodes.values():
        nid, cls = str(node["id"]), node.get("type")
        if not cls or cls in wfconvert.NOTES | wfconvert.REROUTES | {"SetNode", "GetNode"}:
            continue
        mode = conv.mode(root, node)
        linked = {i["name"] for i in node.get("inputs") or [] if i.get("link") is not None}
        info = infos.get(cls) or {}
        title = str(node.get("title") or conv.subs.get(cls, {}).get("name") or info.get("display_name") or cls)
        if cls in conv.subs:
            if mode:
                continue
            rows = [r for r in conv.host_widgets(root, node) if not (r["slot"] and r["name"] in linked)]
            if rows:
                panels.append(title)
            after_file = False
            for r in rows:
                spec = r["spec"]
                w = ui_field(r["key"], nid, title, cls, r["name"], spec["type"], spec["options"], r["value"], str(r["label"]))
                if w is None:
                    continue
                inner = [root_id(t) for t in r["targets"]]
                w["role"] = panel_role(w, spec, any(i in negatives for i in inner))
                if after_file and w["kind"] in ("int", "float") and re.search(r"strength|weight", w["name"] + w["label"], re.I):
                    w["role"] = "files"  # the strength of a LoRA stands next to its file
                after_file = w["role"] == "files"
                w["panel"] = True
                w["soft"] = w.pop("missing", False)  # a file only some of the modes need: told about, not demanded
                widgets.append(w)
            continue
        media = next((n for c, n in MEDIA if c == cls), None)
        if media:
            if media in linked:
                continue
            row = next((x for x in conv.widgets(root, node) if x[0] == media), None)
            if row is None or not any(o.get("links") for o in node.get("outputs") or []):
                continue
            options = [str(o) for o in row[2].get("options") or []]
            widgets.append({"key": f"{nid}.{media}", "node": nid, "title": title, "label": title, "cls": cls, "name": media, "value": row[3],
                            "role": "media", "mkind": MEDIA[(cls, media)], "kind": "file", "on": not mode, "optional": bool(mode),
                            "has_default": str(row[3]) in options})
            continue
        if mode:
            continue
        for name, typ, opts, value in conv.widgets(root, node):
            if name in linked or name in TECHNICAL and cls not in OUTPUTS_VIDEO | {"SaveImage"} or typ in wfconvert.NOT_SENT:
                continue
            label = name
            if cls == "PrimitiveNode":
                typ, opts, target = primitive_target(conv, root, node)
                label = title if title != "PrimitiveNode" else target
            w = ui_field(f"{nid}.{name}", nid, title, cls, name, typ, opts, value, label)
            if w is None:
                continue
            sp = {k: w[k] for k in ("kind", "options", "multiline", "value") if k in w}
            w["role"] = role_of("Primitive" if cls == "PrimitiveNode" else cls, name, label if cls == "PrimitiveNode" else title, sp, nid in negatives)
            if name in TECHNICAL:
                w["role"] = "other"
            widgets.append(w)
    if not any(n["class_type"] in OUTPUTS_VIDEO | {"SaveImage"} or n["class_type"].startswith("Save") for n in graph.values()):
        notes.append("В этом workflow нет узла сохранения (видео или изображения): результат не попадёт в Библиотеку.")
    missing = [{"id": g.eid(n["id"]), "cls": n["type"], "title": str(n.get("title") or n["type"])} for g, n in conv.missing()]
    return {"widgets": widgets, "missing_nodes": missing, "notes": notes, "ui": True, "panels": panels}


def report(graph, infos):
    return analyze_ui(graph, infos) if wfconvert.is_ui(graph) else analyze(graph, infos)


def root_id(target):
    g, node, _ = target
    return g.eid(node["id"])


def panel_role(w, spec, negative):
    label = w["label"] + " " + w["name"]
    if w["kind"] == "string" and not w["file"]:
        if w["multiline"] or "prompt" in label.lower() or spec["name"] in PROMPT_NAMES:
            return "negative" if negative or re.search(r"negative|негатив", label, re.I) else "prompt"
        return "field"
    if w["file"]:
        return "files"
    if w["kind"] in ("int", "float") and re.search(r"\bseed\b|_seed", label, re.I):
        return "seed"
    return "field"


def primitive_target(conv, g, node):
    """A primitive node has no type of its own: it is a copy of the field it feeds."""
    for out in node.get("outputs") or []:
        for lid in out.get("links") or []:
            ln = g.links.get(lid)
            target = g.nodes.get(ln[2]) if ln else None
            slots = (target or {}).get("inputs") or []
            if target and ln[3] < len(slots):
                spec = conv.inner_widget(g, target, slots[ln[3]]["name"])
                if spec:
                    return spec["type"], spec["options"], slots[ln[3]]["name"]
    return "*", {}, "value"


def build_ui(workflow, infos, report, values, uploads, on):
    """What goes to ComfyUI: the form's values in their places, inputs switched on or off, everything converted."""
    typed, modes = {}, {}
    for w in report["widgets"]:
        key = w["key"]
        if w["role"] == "media":
            typed[key] = uploads.get(key) or values.get(key) or w["value"]
            use = bool(uploads.get(key)) or bool(on.get(key, w["on"]))
            if use != w["on"]:
                modes[w["node"]] = 0 if use else wfconvert.BYPASSED
        elif key in values:
            try:
                typed[key] = by_kind(values[key], w)
            except (TypeError, ValueError):
                pass
    return wfconvert.roll_prompts(wfconvert.convert(workflow, infos, typed, modes), infos)


def by_kind(value, w):
    if w["kind"] == "bool":
        return value in (True, "true", "True", "1", 1)
    if w["kind"] == "int":
        return int(float(value)) if not isinstance(value, int) else value
    if w["kind"] == "float":
        return float(value)
    return value if isinstance(value, str) else str(value)


def coerce(value, original):
    if isinstance(original, bool):
        return value in (True, "true", "True", "1", 1)
    if isinstance(original, int):
        return int(float(value))
    if isinstance(original, float):
        return float(value)
    return value if isinstance(value, str) else str(value)


def apply_values(graph, values, uploads):
    """A copy of the workflow with the form's values and uploaded file names put in."""
    g = copy.deepcopy(graph)
    for source in (values, uploads):
        for key, value in source.items():
            nid, _, name = key.partition(".")
            node = g.get(nid)
            if not node or name not in node["inputs"] or is_link(node["inputs"][name]):
                continue
            try:
                node["inputs"][name] = coerce(value, node["inputs"][name])
            except (TypeError, ValueError):
                pass
    return g
