"""An ordinary ComfyUI workflow file -> the API format ComfyUI runs, by the rules of ComfyUI's own interface.

«Export (API)» loses what the simple form needs: the settings block with its labels (a subgraph with promoted
widgets) is taken to pieces and switched-off inputs are thrown away. The ordinary file still has all of it, so the
app keeps that file, puts the form's values in and converts it here, right before the run.

Checked against the output of ComfyUI's interface (graphToPrompt) on several hundred workflows, see tests/test_wfconvert.py.
"""
import copy
import random
import re

MUTED, BYPASSED = 2, 4
# input types that ComfyUI's interface draws as widgets; every other type is a socket
WIDGETS = {"INT", "FLOAT", "BOOLEAN", "STRING", "MARKDOWN", "COMBO", "COLOR", "BOUNDING_BOX", "CHART", "GALLERIA", "PAINTER",
           "COMPOSITOR", "TEXTAREA", "CURVE", "RANGE", "VIDEO_EDIT", "VIDEO_CONCAT", "BOUNDING_BOXES", "COLORS", "COMFY_DYNAMICCOMBO_V3",
           "COMFY_DYNAMICGROUP_V3",
           "IMAGEUPLOAD", "AUDIOUPLOAD", "AUDIO_UI", "RESOLUTION_PREVIEW", "IMAGECOMPARE", "LIGHT_INFO_PREVIEW", "WEBCAM", "LOAD_3D"}
# widgets of the interface itself: they take a place among the saved values but never go to ComfyUI
NOT_SENT = {"IMAGEUPLOAD", "AUDIOUPLOAD", "AUDIO_UI", "RESOLUTION_PREVIEW", "LIGHT_INFO_PREVIEW", "COMFY_DYNAMICGROUP_V3"}
NOTES = {"Note", "MarkdownNote", "Label (rgthree)", "Bookmark (rgthree)", "Fast Groups Bypasser (rgthree)", "Fast Groups Muter (rgthree)",
         "Fast Bypasser (rgthree)", "Fast Muter (rgthree)"}
REROUTES = {"Reroute", "Reroute (rgthree)"}
CONTROL = {"fixed", "increment", "decrement", "randomize", "increment-wrap"}


class ConvertError(ValueError):
    pass


def is_ui(graph):
    return isinstance(graph, dict) and isinstance(graph.get("nodes"), list)


def subgraphs(workflow):
    return {s["id"]: s for s in ((workflow.get("definitions") or {}).get("subgraphs") or []) if isinstance(s, dict) and "nodes" in s}


def classes(workflow):
    """Every node class ComfyUI has to know (for /object_info)."""
    subs = subgraphs(workflow)
    every = list(workflow["nodes"]) + [n for s in subs.values() for n in s["nodes"]]
    return {n["type"] for n in every if n.get("type") and n["type"] not in subs and n["type"] not in NOTES | REROUTES | {"PrimitiveNode", "SetNode", "GetNode"}}


def inputs_of(info):
    """(name, type, options) of a node class in the order its widgets are drawn."""
    out = []
    order = info.get("input_order") or {}
    for section in ("required", "optional"):
        entries = (info.get("input") or {}).get(section) or {}
        for name in order.get(section) or list(entries):
            if name in entries:
                out.append(_entry(name, entries[name]))
    for name, typ, opts in list(out):  # the interface adds an upload button after everything else
        for flag in ("image_upload", "animated_image_upload", "video_upload"):
            if opts.get(flag) and not any(n == "upload" for n, _, _ in out):
                out.append(("upload", "IMAGEUPLOAD", {}))
        if opts.get("audio_upload"):
            out += [("audioUI", "AUDIO_UI", {}), ("upload", "AUDIOUPLOAD", {})]
    return out


def _entry(name, entry):
    entry = entry if isinstance(entry, (list, tuple)) and entry else ["*"]
    opts = entry[1] if len(entry) > 1 and isinstance(entry[1], dict) else {}
    typ = entry[0]
    if isinstance(typ, list):
        return name, "COMBO", dict(opts, options=typ)
    return name, typ, opts


def _default(typ, opts):
    if "default" in opts:
        return opts["default"]
    if typ == "COMBO":
        options = opts.get("options") or []
        return options[0] if options else None
    if typ == "COMFY_DYNAMICCOMBO_V3":
        options = opts.get("options") or []
        return options[0]["key"] if options else None
    if typ == "COMFY_DYNAMICGROUP_V3":
        return opts.get("min") or 0
    if typ == "IMAGECOMPARE":
        return ["", ""]
    return {"INT": 0, "FLOAT": 0, "BOOLEAN": False, "STRING": ""}.get(typ)


def _controlled(name, typ, opts):
    flag = opts.get("control_after_generate")
    return bool(flag) if flag is not None else typ == "INT" and name in ("seed", "noise_seed")


def widget_specs(info, node):
    """[(name, type, options, value)] of a node: the class description joined with the values saved in the file."""
    saved = node.get("widgets_values")
    named = node.get("widgets_values_named") if isinstance(node.get("widgets_values_named"), dict) else saved if isinstance(saved, dict) else None
    queue = list(saved) if isinstance(saved, list) else []
    out = []

    def take(name, typ, opts):
        if named is not None:
            return named[name] if name in named else _default(typ, opts)
        return queue.pop(0) if queue else _default(typ, opts)

    def add(name, typ, opts):
        typ = opts.get("widgetType") or typ
        if opts.get("forceInput") or typ not in WIDGETS:
            return
        value = take(name, typ, opts)
        out.append((name, typ, opts, value))
        if typ == "COMFY_DYNAMICCOMBO_V3":
            chosen = next((o for o in opts.get("options") or [] if o.get("key") == value), None)
            for section in ("required", "optional"):
                for child, entry in (((chosen or {}).get("inputs") or {}).get(section) or {}).items():
                    _, ctyp, copts = _entry(child, entry)
                    add(f"{name}.{child}", ctyp, copts)
        elif typ == "COMFY_DYNAMICGROUP_V3":  # rows the user adds: their number, then the fields of every row
            for i in range(value if isinstance(value, int) else 0):
                for section in ("required", "optional"):
                    for child, entry in ((opts.get("template") or {}).get(section) or {}).items():
                        _, ctyp, copts = _entry(child, entry)
                        add(f"{name}.{i}.{child}", ctyp, copts)
        elif _controlled(name, typ, opts) and named is None and queue and queue[0] in CONTROL:
            queue.pop(0)

    for name, typ, opts in inputs_of(info):
        add(name, typ, opts)
    return out


def dynamic_prompt(text):
    """{a|b} picks one at random, // and /* */ are comments: ComfyUI's interface does this to prompts before a run."""
    text = re.sub(r"/\*[\s\S]*?\*/|//.*", "", text)
    out, i = "", 0
    while i < len(text):
        c = text[i]
        i += 1
        if c == "\\":
            out += "\\" + text[i:i + 1]
            i += 1
        elif c == "{":
            options, choice, depth = [], "", 0
            while i < len(text):
                c = text[i]
                i += 1
                if c == "\\":
                    choice += "\\" + text[i:i + 1]
                    i += 1
                    continue
                if c == "{":
                    depth += 1
                elif c == "}":
                    if not depth:
                        break
                    depth -= 1
                elif c == "|" and not depth:
                    options.append(choice)
                    choice = ""
                    continue
                choice += c
            out += dynamic_prompt(random.choice(options + [choice]))
        else:
            out += c
    return re.sub(r"\\([{}|])", r"\1", out)


def _types(t):
    return {x.strip().lower() for x in str(t).split(",")}


def _fits(a, b):
    if a in ("", "*", 0, None) or b in ("", "*", 0, None):
        return True
    return bool(_types(a) & _types(b)) or "*" in _types(a) | _types(b)


class _Graph:
    """One graph of the file: the root, or a subgraph as it stands inside one of its host nodes."""

    def __init__(self, data, path, parent=None, host=None):
        self.path, self.parent, self.host, self.data = path, parent, host, data
        self.nodes = {str(n["id"]): n for n in data["nodes"]}
        self.links = {}
        for ln in data.get("links") or []:
            if isinstance(ln, dict):
                self.links[ln["id"]] = (str(ln["origin_id"]), ln["origin_slot"], str(ln["target_id"]), ln["target_slot"])
            elif isinstance(ln, (list, tuple)) and len(ln) >= 5:
                self.links[ln[0]] = (str(ln[1]), ln[2], str(ln[3]), ln[4])

    def eid(self, nid):
        return ":".join([*self.path, str(nid)])


class Converter:
    def __init__(self, workflow, infos, values=None, modes=None):
        """values: {"node id.widget name": value}, modes: {"node id": mode}; ids as ComfyUI writes them ("94", "94:25")."""
        self.infos, self.values, self.modes = infos, values or {}, modes or {}
        self.subs = subgraphs(workflow)
        self.root = _Graph(workflow, [])
        self._inner, self._hosts = {}, {}

    # ---------- structure ----------

    def mode(self, g, node):
        return self.modes.get(g.eid(node["id"]), node.get("mode") or 0)

    def inner(self, g, node):
        key = g.eid(node["id"])
        if key not in self._inner:
            if len(g.path) > 20:
                raise ConvertError("В этом workflow блоки вложены сами в себя.")
            self._inner[key] = _Graph(self.subs[node["type"]], [*g.path, str(node["id"])], g, node)
        return self._inner[key]

    def host_widgets(self, g, node):
        """[{name, label, value, targets}] - the settings a subgraph shows on its block, in the block's order.
        targets: [(inner graph, inner node, input name)]"""
        key = g.eid(node["id"])
        if key in self._hosts:
            return self._hosts[key]
        sub, ig = self.subs[node["type"]], self.inner(g, node)
        labels = {i["name"]: i.get("label") for i in node.get("inputs") or []}
        saved = node.get("widgets_values")
        named = node.get("widgets_values_named")
        saved = list(saved) if isinstance(saved, list) else []
        rows, taken = [], set()

        def targets_of(inp):
            out = []
            for lid in inp.get("linkIds") or []:
                ln = ig.links.get(lid)
                target = ig.nodes.get(ln[2]) if ln else None
                slots = (target or {}).get("inputs") or []
                if target and ln[3] < len(slots):
                    out.append((ig, target, slots[ln[3]]["name"]))
            return out

        self._hosts[key] = rows  # a block inside itself must not loop
        for inp in sub.get("inputs") or []:
            targets = targets_of(inp)
            found = [f for f in (self.inner_widget(*t) for t in targets) if f]
            if not found:
                continue
            rows.append({"name": inp["name"], "label": labels.get(inp["name"]) or inp.get("label") or inp["name"],
                         "value": found[0]["value"], "targets": targets, "slot": True,
                         "spec": next((f for f in found if f["type"] == "COMBO"), found[0])})
            taken |= {(str(t[1]["id"]), t[2]) for t in targets}
        proxies = (node.get("properties") or {}).get("proxyWidgets")
        if isinstance(proxies, list) and proxies:  # older files: a list of "inner node, widget", values in the same order
            by_target = {(str(t[1]["id"]), t[2]): r for r in rows for t in r["targets"]}
            ordered = []
            for i, entry in enumerate(proxies):
                if not isinstance(entry, list) or len(entry) < 2:
                    continue
                nid, name = str(entry[0]), str(entry[1])
                row = by_target.get((nid, name)) or next((r for r in rows if nid == "-1" and r["name"] == name), None)
                if row is None:
                    bare = re.sub(r"^(\s*\d+\s*:\s*)+", "", name)
                    target = ig.nodes.get(nid)
                    spec = self.inner_widget(ig, target, bare) if target else None
                    if spec is None or bare.startswith("$$"):
                        continue
                    row = {"name": bare, "label": bare, "value": spec["value"], "spec": spec, "targets": [(ig, target, bare)], "slot": False}
                if i < len(saved) and saved[i] is not None:
                    row["value"] = saved[i]
                if row not in ordered:
                    ordered.append(row)
            rows[:] = ordered + [r for r in rows if r not in ordered]
        elif isinstance(named, dict):
            for r in rows:
                r["value"] = named.get(r["name"], r["value"])
        else:
            for r, v in zip(rows, saved):
                if v is not None:
                    r["value"] = v
        seen = {}
        for r in rows:
            n = seen[r["name"]] = seen.get(r["name"], 0) + 1
            r["key"] = f"{key}.{r['name']}" + (f"#{n}" if n > 1 else "")
            if r["key"] in self.values:
                r["value"] = self.values[r["key"]]
        return rows

    def inner_widget(self, g, node, name):
        """{type, options, value} of a widget by name, also when it sits on a nested block."""
        if node is None:
            return None
        if node["type"] in self.subs:
            row = next((r for r in self.host_widgets(g, node) if r["name"] == name), None)
            return dict(row["spec"], value=row["value"]) if row else None
        for n, typ, opts, value in self.widgets(g, node):
            if n == name:
                return {"type": typ, "options": opts, "value": value, "node": node, "name": name}
        return None

    def widgets(self, g, node):
        if node["type"] == "PrimitiveNode":
            values = node.get("widgets_values") or [None]
            return [("value", "*", {}, values[0] if isinstance(values, list) else None)]
        info = self.infos.get(node["type"])
        rows = widget_specs(info, node) if info else []
        if node["type"] == "CustomCombo":
            rows = custom_combo(node)
        prefix = g.eid(node["id"]) + "."
        return [(n, t, o, self.values.get(prefix + n, v)) for n, t, o, v in rows]

    # ---------- links ----------

    def resolve_input(self, g, node, slot, typ=None, depth=0):
        """("link", id, slot), ("value", v) or None for one input of a node."""
        inputs = node.get("inputs") or []
        if slot >= len(inputs) or depth > 400:
            return None
        inp = inputs[slot]
        ln = g.links.get(inp.get("link")) if inp.get("link") is not None else None
        if not ln:
            return None
        typ = typ or inp.get("type")
        if ln[0] == "-10":  # from the edge of the subgraph: whatever its host node gets there
            sub_inputs = g.data.get("inputs") or []
            if ln[1] >= len(sub_inputs):
                return None
            return self.resolve_host(g, sub_inputs[ln[1]]["name"], typ, depth)
        origin = g.nodes.get(ln[0])
        return self.resolve_output(g, origin, ln[1], typ, depth + 1) if origin else None

    def resolve_host(self, g, name, typ, depth):
        slots = g.host.get("inputs") or []
        i = next((i for i, x in enumerate(slots) if x["name"] == name), None)
        if i is not None and slots[i].get("link") is not None:
            return self.resolve_input(g.parent, g.host, i, typ, depth + 1)
        row = next((r for r in self.host_widgets(g.parent, g.host) if r["name"] == name and r["slot"]), None)
        return ("value", row["value"]) if row else None

    def resolve_output(self, g, node, slot, typ, depth):
        mode = self.mode(g, node)
        if mode == MUTED:
            return None
        inputs, outputs = node.get("inputs") or [], node.get("outputs") or []
        if mode == BYPASSED:
            i = self.bypass_slot(inputs, outputs[slot].get("type") if slot < len(outputs) else "*", slot, typ)
            return None if i < 0 else self.resolve_input(g, node, i, None, depth + 1)
        kind = node["type"]
        if kind in self.subs:
            ig, subs = self.inner(g, node), self.subs[kind].get("outputs") or []
            if slot >= len(subs):
                return None
            for lid in subs[slot].get("linkIds") or []:
                ln = ig.links.get(lid)
                if not ln:
                    continue
                if ln[0] == "-10":
                    return self.resolve_host(ig, (ig.data.get("inputs") or [])[ln[1]]["name"], typ, depth + 1)
                origin = ig.nodes.get(ln[0])
                return self.resolve_output(ig, origin, ln[1], typ, depth + 1) if origin else None
            return None
        if kind in REROUTES:
            return self.resolve_input(g, node, 0, typ, depth + 1)
        if kind == "PrimitiveNode":
            return "value", self.widgets(g, node)[0][3]
        if kind == "GetNode":
            name = (node.get("widgets_values") or [None])[0]
            source = next((n for n in g.nodes.values() if n["type"] == "SetNode" and (n.get("widgets_values") or [None])[0] == name), None)
            return self.resolve_input(g, source, 0, typ, depth + 1) if source else None
        if kind == "SetNode":
            return self.resolve_input(g, node, 0, typ, depth + 1)
        if kind in NOTES:
            return None
        return "link", g.eid(node["id"]), slot

    @staticmethod
    def bypass_slot(inputs, out_type, slot, typ):
        """Which input a switched-off node passes on (the interface's own rule)."""
        if typ in ("*", "", None):
            return (slot if len(inputs) > slot else 0) if inputs else -1
        if slot < len(inputs) and _fits(inputs[slot].get("type"), out_type) and _fits(inputs[slot].get("type"), typ):
            return slot
        for i, x in enumerate(inputs):
            if x.get("type") == typ:
                return i
        return next((i for i, x in enumerate(inputs) if _fits(x.get("type"), out_type) and _fits(x.get("type"), typ)), -1)

    # ---------- result ----------

    def walk(self, g=None):
        """(graph, node) of every node that runs, blocks opened."""
        g = g or self.root
        for node in g.nodes.values():
            if not node.get("type") or self.mode(g, node) in (MUTED, BYPASSED):
                continue
            if node["type"] in self.subs:
                yield from self.walk(self.inner(g, node))
            elif node["type"] not in NOTES | REROUTES | {"PrimitiveNode", "SetNode", "GetNode"}:
                yield g, node

    @staticmethod
    def linked(node):
        return any(i.get("link") is not None for i in node.get("inputs") or []) or any(o.get("links") for o in node.get("outputs") or [])

    def missing(self):
        """Nodes that would run but ComfyUI does not know."""
        return [(g, n) for g, n in self.walk() if n["type"] not in self.infos and self.linked(n)]

    def loose(self, g):
        """Settings of a block shown without a socket of their own (older files): inner widget -> value."""
        if g.host is None:
            return {}
        return {(str(t[1]["id"]), t[2]): r["value"] for r in self.host_widgets(g.parent, g.host) if not r["slot"] for t in r["targets"]}

    def convert(self):
        out = {}
        for g, node in self.walk():
            inputs = {}
            loose = self.loose(g)
            for name, typ, opts, value in self.widgets(g, node):
                if typ in NOT_SENT:
                    continue
                value = loose.get((str(node["id"]), name), value)
                inputs[name] = {"__value__": value} if isinstance(value, list) else value
            for slot, inp in enumerate(node.get("inputs") or []):
                got = self.resolve_input(g, node, slot)
                if got is None:
                    continue
                if got[0] == "link":
                    inputs[inp["name"]] = [got[1], got[2]]
                else:
                    inputs[inp["name"]] = {"__value__": got[1]} if isinstance(got[1], list) else got[1]
            if node["type"] == "CustomCombo":  # the number of the choice is what the workflow switches by
                options = [v for k, v in inputs.items() if k.startswith("option")]
                if inputs.get("choice") in options:
                    inputs["index"] = options.index(inputs["choice"])
            info = self.infos.get(node["type"])
            if info is None and not self.linked(node):
                continue  # a label or a bookmark of some node pack: drawn in ComfyUI, never run
            info = info or {}
            out[g.eid(node["id"])] = {"inputs": inputs, "class_type": node["type"],
                                      "_meta": {"title": node.get("title") or info.get("display_name") or node["type"]}}
        for node in out.values():
            for name, v in list(node["inputs"].items()):
                if isinstance(v, list) and len(v) == 2 and v[0] not in out:
                    del node["inputs"][name]
        return out


def custom_combo(node):
    """The node whose list of choices the author typed in: the choice, its number, then the choices."""
    values = list(node.get("widgets_values") or [])
    choice, index = (values + [None, 0])[:2]
    options = values[2:] if len(values) > 2 and not isinstance(index, str) else [v for v in values[1:]]
    shown = [str(o) for o in options if o not in ("", None)]
    rows = [("choice", "COMBO", {"options": shown}, choice), ("index", "INT", {}, index if isinstance(index, int) else 0)]
    return rows + [(f"option{i + 1}", "STRING", {}, o) for i, o in enumerate(options)]


def roll_prompts(graph, infos):
    """Plays the {a|b} choices of the prompts, as the interface does when Run is pressed."""
    for node in graph.values():
        for name, typ, opts in inputs_of(infos.get(node["class_type"]) or {}):
            if typ == "STRING" and opts.get("dynamicPrompts") and isinstance(node["inputs"].get(name), str):
                node["inputs"][name] = dynamic_prompt(node["inputs"][name])
    return graph


def convert(workflow, infos, values=None, modes=None):
    return Converter(copy.deepcopy(workflow), infos, values, modes).convert()
