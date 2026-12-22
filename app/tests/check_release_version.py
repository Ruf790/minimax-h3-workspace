"""Offline checks for the two-component release version and EXE version resource."""
import asyncio
import re
import sys
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).parents[1]
sys.path.insert(0, str(APP))
import updater
from version import APP_VERSION


class Response:
    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def json(self):
        return {"tag_name": "v2.8", "html_url": "https://github.com/Yuliya1310/minimax-h3-workspace/releases/tag/v2.8",
                "assets": [{"name": updater.ASSET, "browser_download_url": updater.DOWNLOAD_PREFIX + "v2.8/" + updater.ASSET}]}


class Session:
    def get(self, *args, **kwargs):
        return Response()


assert APP_VERSION == "2.8"
assert updater.parse("v2.8") > updater.parse("2.7.9")
assert updater.parse("2.8") == updater.parse("2.8.0")
with patch.object(updater, "APP_VERSION", "2.7.9"), patch.object(updater, "is_workspace_build", return_value=False):
    info = asyncio.run(updater.check(Session()))
    assert info["available"] and info["version"] == "2.8", info
spec = (APP / "build/h3studio.spec").read_text(encoding="utf-8")
source = spec[spec.index("_ver ="):spec.index("a = Analysis(")]
namespace = {"APP": APP, "re": re}
# Inspect resource construction without writing the generated file or building the app.
source = source[:source.index("VI.write_text(")]
exec(source, namespace)
assert namespace["_v"] == (2, 8, 0, 0)
assert namespace["_display_version"] == "2.8"
assert '#define AppVersion "2.8"' in (APP / "build/h3studio.iss").read_text(encoding="utf-8")
print("PASS: app/installer version 2.8; EXE display version 2.8; Windows numeric resource 2.8.0.0; updater recognizes v2.8 and displays 2.8.")
