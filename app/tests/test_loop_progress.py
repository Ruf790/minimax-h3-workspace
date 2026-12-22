"""Nodes inside a ComfyUI loop run as copies with ids of their own: the progress line must still follow them."""
import asyncio
import inspect
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server

OWNER = next(c for _, c in inspect.getmembers(server, inspect.isclass) if "on_comfy_event" in vars(c))


class LoopProgressTests(unittest.TestCase):
    def test_copies_are_followed(self):
        sent = []

        async def send(job, stage, step=None, total=None, node=None):
            job["stage"] = stage
            sent.append((stage, step, total))

        job = {"prompt_id": "p", "state": "running", "stage": None, "stages": {"94:78": "sample", "94:2": "encode"}}
        app = SimpleNamespace(jobs={"p": job}, send_stage=send)

        async def run():
            for t, d in (("executing", {"node": "94:2", "display_node": "94:2"}),
                         ("executing", {"node": "94:411.0.0.5", "display_node": "94:78"}),
                         ("progress", {"node": "94:411.0.0.5", "value": 3, "max": 6}),
                         ("executing", {"node": "94:78"}), ("progress", {"node": "94:78", "value": 1, "max": 6})):
                await OWNER.on_comfy_event(app, {"type": t, "data": dict(d, prompt_id="p")})
        asyncio.run(run())
        self.assertEqual(sent, [("encode", None, None), ("sample", None, None), ("sample", 3, 6), ("sample", None, None), ("sample", 1, 6)])


if __name__ == "__main__":
    unittest.main()
