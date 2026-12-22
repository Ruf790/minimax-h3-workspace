"""An ordinary workflow file -> what ComfyUI runs, and the form made of it. No ComfyUI needed.

The rules were taken from ComfyUI's interface and compared with its own output (graphToPrompt) on several hundred workflows;
these small graphs keep the rules from getting lost.
"""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import customwf as cw
import wfconvert as wc


def node(name, **req):
    return {"display_name": name, "input": {"required": req}, "input_order": {"required": list(req)}}


INFOS = {
    "LoadImage": node("Load Image", image=[["a.png", "b.png"], {"image_upload": True}]),
    "Encode": node("Encode", image=["IMAGE", {}], text=["STRING", {"multiline": True, "dynamicPrompts": True}]),
    "Sampler": node("Sampler", positive=["C", {}], negative=["C", {}], seed=["INT", {"min": 0}], steps=["INT", {}], cfg=["FLOAT", {}]),
    "CLIPTextEncode": node("Text", text=["STRING", {"multiline": True, "dynamicPrompts": True}]),
    "UNETLoader": node("Model", unet_name=[["here.safetensors"], {}]),
    "CustomCombo": node("Custom", choice=["COMBO", {"options": []}]),
    "Resize": node("Resize", image=["IMAGE", {}], how=["COMFY_DYNAMICCOMBO_V3", {"options": [
        {"key": "size", "inputs": {"required": {"width": ["INT", {"default": 512}], "height": ["INT", {"default": 512}]}}},
        {"key": "scale", "inputs": {"required": {"by": ["FLOAT", {"default": 1.0}]}}}]}], method=[["lanczos", "area"], {}]),
    "SaveImage": node("Save", images=["IMAGE", {}], filename_prefix=["STRING", {}]),
}


def n(i, typ, inputs=(), outputs=(), values=None, **more):
    """inputs / outputs: (name, type, link or list of links)"""
    return {"id": i, "type": typ, "mode": 0, "inputs": [{"name": a, "type": t, "link": k} for a, t, k in inputs],
            "outputs": [{"name": a, "type": t, "links": k} for a, t, k in outputs], "widgets_values": values or [], **more}


def panel():
    """Two switched-off pictures, a block with its settings brought out, a saver."""
    sub = {"id": "block", "name": "Block", "inputs": [
        {"name": "image", "type": "IMAGE", "linkIds": [1]}, {"name": "last", "type": "IMAGE", "linkIds": []},
        {"name": "mode", "type": "COMBO", "linkIds": [2]}, {"name": "prompt", "type": "STRING", "linkIds": [3]},
        {"name": "seed", "type": "INT", "linkIds": [4]}, {"name": "cfg", "type": "FLOAT", "linkIds": [5]}, {"name": "file", "type": "COMBO", "linkIds": [6]}],
        "outputs": [{"name": "IMAGE", "type": "IMAGE", "linkIds": [9]}],
        "nodes": [n(1, "CustomCombo", [("choice", "COMBO", 2)], [], ["Text only", 0, "Text only", "Start (first frame)", "End (last frame)", ""]),
                  n(2, "Encode", [("image", "IMAGE", 1), ("text", "STRING", 3)], [("IMAGE", "IMAGE", [9])], ["inside"]),
                  n(3, "Sampler", [("positive", "C", None), ("negative", "C", None), ("seed", "INT", 4), ("steps", "INT", None), ("cfg", "FLOAT", 5)], [], [1, "fixed", 8, 1.5]),
                  n(4, "UNETLoader", [("unet_name", "COMBO", 6)], [], ["x.safetensors"])],
        "links": [{"id": k, "origin_id": -10, "origin_slot": s, "target_id": t, "target_slot": ts} for k, s, t, ts in
                  [(1, 0, 2, 0), (2, 2, 1, 0), (3, 3, 2, 1), (4, 4, 3, 2), (5, 5, 3, 4), (6, 6, 4, 0)]]
        + [{"id": 9, "origin_id": 2, "origin_slot": 0, "target_id": -20, "target_slot": 0}]}
    labels = {"image": "First frame", "last": "Last frame", "mode": "Mode", "prompt": "Prompt", "seed": "Seed", "cfg": "Strength (0 = off)", "file": "Model file"}
    host = n(9, "block", [(i["name"], i["type"], {"image": 11, "last": 12}.get(i["name"])) for i in sub["inputs"]], [("IMAGE", "IMAGE", [13])],
             ["Text only", "a {cat|cat}", 7, 2, "absent.safetensors"])
    for i in host["inputs"]:
        i["label"] = labels[i["name"]]
    off = {"mode": 4}
    return {"nodes": [n(5, "LoadImage", [], [("IMAGE", "IMAGE", [11])], ["a.png", "image"], title="First frame", **off),
                      n(6, "LoadImage", [], [("IMAGE", "IMAGE", [12])], ["b.png", "image"], title="Last frame", **off),
                      host, n(10, "SaveImage", [("images", "IMAGE", 13)], [], ["out"]), n(20, "MarkdownNote", values=["read me"])],
            "links": [[11, 5, 0, 9, 0, "IMAGE"], [12, 6, 0, 9, 1, "IMAGE"], [13, 9, 0, 10, 0, "IMAGE"]], "definitions": {"subgraphs": [sub]}}


class ConvertTests(unittest.TestCase):
    def test_block_is_opened_and_its_values_go_inside(self):
        g = wc.convert(panel(), INFOS)
        self.assertEqual(set(g), {"9:1", "9:2", "9:3", "9:4", "10"})
        self.assertEqual(g["9:3"]["inputs"], {"seed": 7, "steps": 8, "cfg": 2})
        self.assertEqual(g["9:2"]["inputs"], {"text": "a {cat|cat}"})  # the picture is off: no input at all
        self.assertEqual(g["10"]["inputs"], {"images": ["9:2", 0], "filename_prefix": "out"})
        self.assertEqual(wc.roll_prompts(g, INFOS)["9:2"]["inputs"]["text"], "a cat")

    def test_named_and_older_lists_of_values(self):
        w = panel()
        host = next(x for x in w["nodes"] if x["id"] == 9)
        host["widgets_values_named"], host["widgets_values"] = {"cfg": 3.5, "mode": "End (last frame)"}, []
        g = wc.convert(w, INFOS)
        self.assertEqual((g["9:3"]["inputs"]["cfg"], g["9:1"]["inputs"]["index"]), (3.5, 2))
        w = panel()
        host = next(x for x in w["nodes"] if x["id"] == 9)
        host["properties"] = {"proxyWidgets": [["3", "steps"], ["3", "cfg"], ["-1", "prompt"]]}
        host["widgets_values"] = [30, 4.5, "old"]
        g = wc.convert(w, INFOS)
        self.assertEqual((g["9:3"]["inputs"]["steps"], g["9:3"]["inputs"]["cfg"], g["9:2"]["inputs"]["text"]), (30, 4.5, "old"))

    def test_bypass_mute_reroute_primitive_and_set_get(self):
        w = {"nodes": [n(1, "LoadImage", [], [("IMAGE", "IMAGE", [1])], ["a.png", "image"]),
                       n(2, "Resize", [("image", "IMAGE", 1)], [("IMAGE", "IMAGE", [2])], ["scale", 2.0, "area"], mode=4),
                       n(3, "Reroute", [("", "*", 2)], [("", "IMAGE", [3])]),
                       n(4, "SetNode", [("IMAGE", "IMAGE", 3)], [], ["pic"]), n(5, "GetNode", [], [("IMAGE", "IMAGE", [4, 5])], ["pic"]),
                       n(6, "Encode", [("image", "IMAGE", 4), ("text", "STRING", 6)], [("IMAGE", "IMAGE", [7])], ["unused"]),
                       n(7, "PrimitiveNode", [], [("STRING", "STRING", [6])], ["typed", "fixed"]),
                       n(8, "SaveImage", [("images", "IMAGE", 7)], [], ["x"]), n(9, "SaveImage", [("images", "IMAGE", 5)], [], ["y"], mode=2)],
             "links": [[1, 1, 0, 2, 0, "IMAGE"], [2, 2, 0, 3, 0, "IMAGE"], [3, 3, 0, 4, 0, "IMAGE"], [4, 5, 0, 6, 0, "IMAGE"], [5, 5, 0, 9, 0, "IMAGE"],
                       [6, 7, 0, 6, 1, "STRING"], [7, 6, 0, 8, 0, "IMAGE"]]}
        g = wc.convert(w, INFOS)
        self.assertEqual(set(g), {"1", "6", "8"})
        self.assertEqual(g["6"]["inputs"], {"image": ["1", 0], "text": "typed"})
        w["nodes"][1]["mode"] = 0
        g = wc.convert(w, INFOS)
        self.assertEqual(g["2"]["inputs"], {"image": ["1", 0], "how": "scale", "how.by": 2.0, "method": "area"})
        self.assertEqual(g["6"]["inputs"]["image"], ["2", 0])

    def test_dynamic_prompt(self):
        self.assertEqual(wc.dynamic_prompt("x // note\n{a|a} \\{b\\} /* c */d"), "x \na {b} d")

    def test_label_nodes_of_packs_are_not_missing(self):
        w = panel()
        w["nodes"] += [n(30, "Label of some pack"), n(31, "Unknown", [("images", "IMAGE", 13)])]
        r = cw.analyze_ui(w, INFOS)
        self.assertEqual([m["cls"] for m in r["missing_nodes"]], ["Unknown"])


class FormTests(unittest.TestCase):
    def setUp(self):
        self.w, self.report = panel(), cw.analyze_ui(panel(), INFOS)
        self.by = {x["key"]: x for x in self.report["widgets"]}

    def build(self, values=None, uploads=None, on=None):
        before = copy.deepcopy(self.w)
        g = cw.build_ui(self.w, INFOS, self.report, values or {}, uploads or {}, on or {})
        self.assertEqual(self.w, before)  # the saved file stays as it was
        return g

    def test_the_form_is_the_block(self):
        self.assertEqual([(x["label"], x["role"], x["kind"]) for x in self.report["widgets"]], [
            ("First frame", "media", "file"), ("Last frame", "media", "file"), ("Mode", "field", "combo"), ("Prompt", "prompt", "string"),
            ("Seed", "seed", "int"), ("Strength (0 = off)", "field", "float"), ("Model file", "files", "combo"), ("filename_prefix", "other", "string")])
        self.assertEqual(self.by["9.mode"]["options"], ["Text only", "Start (first frame)", "End (last frame)"])
        self.assertTrue(self.by["9.file"]["soft"])  # told about, does not stop the run
        self.assertNotIn("missing", self.by["9.file"])
        self.assertEqual((self.by["5.image"]["on"], self.by["5.image"]["optional"]), (False, True))
        self.assertEqual((self.report["missing_nodes"], self.report["notes"]), ([], []))

    def test_upload_switches_the_input_on(self):
        g = self.build({"9.mode": "Start (first frame)", "9.cfg": "2.5", "9.seed": "11"}, {"5.image": "h3studio/me.png"})
        self.assertEqual(g["5"]["inputs"]["image"], "h3studio/me.png")
        self.assertEqual(g["9:2"]["inputs"]["image"], ["5", 0])
        self.assertEqual((g["9:1"]["inputs"]["choice"], g["9:1"]["inputs"]["index"]), ("Start (first frame)", 1))
        self.assertEqual((g["9:3"]["inputs"]["cfg"], g["9:3"]["inputs"]["seed"]), (2.5, 11))
        self.assertNotIn("6", g)

    def test_settings_of_an_earlier_run_come_back(self):
        g = self.build({"5.image": "h3studio/old.png"}, on={"5.image": True})
        self.assertEqual(g["5"]["inputs"]["image"], "h3studio/old.png")
        self.assertNotIn("5", self.build({"5.image": "h3studio/old.png"}))

    def test_api_files_work_as_before(self):
        api = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": "hi"}}, "2": {"class_type": "UNETLoader", "inputs": {"unet_name": "gone.safetensors"}}}
        cw.validate_api(api)
        r = cw.report(api, INFOS)
        self.assertEqual([x["role"] for x in r["widgets"]], ["prompt", "other"])
        self.assertTrue(r["widgets"][1]["missing"])
        for bad in ({}, [], {"nodes": []}, {"a": 1}):
            with self.assertRaises(ValueError):
                cw.validate_api(bad)


if __name__ == "__main__":
    unittest.main()
