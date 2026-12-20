"""Runtime settings supplied by Supervisor."""

import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
# Release archives include the HA manifest. Local previews use the repository copy.
_manifest = ROOT / "config.yaml"
if not _manifest.exists():
    _manifest = ROOT.parents[1] / "ink_album/config.yaml"
VERSION = re.search(r'^version: "([^"]+)"$', _manifest.read_text(), re.M)[1]
TOKEN = os.getenv("SUPERVISOR_TOKEN")
DATA = Path("/data") if TOKEN else ROOT.parents[1] / ".private/album"

HA = "http://supervisor/core/api"
options = json.loads((DATA / "options.json").read_text()) if TOKEN else {}
SAMPLE = options.get("sample_entity", "sensor.e_paper_4_2_panel_sample")
RESULT = options.get("result_entity", "sensor.e_paper_4_2_panel_result")
FALLBACK = options.get("fallback_automation", "automation.e_paper_4_2_climate")


_zone = None


def set_timezone(name):
    global _zone
    _zone = ZoneInfo(name)


def clock():
    return datetime.now(_zone) if _zone else datetime.now().astimezone()
