"""Check the distribution without importing Home Assistant."""

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "snopud"


def test_package():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    manifest = json.loads((COMPONENT / "manifest.json").read_text())
    assert manifest["domain"] == COMPONENT.name
    assert manifest["version"] == project["version"]
    assert manifest["name"] == json.loads((ROOT / "hacs.json").read_text())["name"]
    assert manifest["config_flow"] and (COMPONENT / "config_flow.py").is_file()
    assert (COMPONENT / "brand/icon.png").read_bytes().startswith(b"\x89PNG")
    assert json.loads((COMPONENT / "translations/en.json").read_text())["config"]
