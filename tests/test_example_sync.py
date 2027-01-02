"""Check that all example galleries share a catalog and current desktop assets."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DIR = ROOT / "examples"
DESKTOP_ASSETS = ROOT / "src/circuitgen/desktop/examples"


def test_every_repository_example_is_published_or_explicitly_excluded():
    catalog = json.loads((DESKTOP_ASSETS / "catalog.json").read_text(encoding="utf-8"))
    names = [entry["id"] for entry in catalog]
    assert len(set(names)) == len(names)
    repository = {path.stem for path in EXAMPLES_DIR.glob("*.json")}
    assert set(names) == repository - {"layout_optimization"}
    assert {entry["id"] for entry in catalog if entry["website"]} == set(names) - {"erc_issues"}
    assert all(entry["name"].strip() for entry in catalog)
    refresh = "Refresh bundled assets with node playground/scripts/copy-assets.mjs --desktop-only"
    for name in names:
        assert (DESKTOP_ASSETS / f"{name}.json").read_bytes() == (EXAMPLES_DIR / f"{name}.json").read_bytes(), refresh
        assert (DESKTOP_ASSETS / f"{name}.svg").read_bytes() == (
            ROOT / "website/static/img" / f"{name}-light.svg"
        ).read_bytes(), refresh
    assert {path.stem for path in DESKTOP_ASSETS.glob("*.svg")} == set(names)
    assert {path.stem for path in DESKTOP_ASSETS.glob("*.json")} == {*names, "catalog"}
