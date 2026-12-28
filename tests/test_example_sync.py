"""Keep repository examples in sync with the website and Playground asset lists."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DIR = ROOT / "examples"

# Examples kept in the repository for tests and documentation, but intentionally
# not published in the website gallery or Playground example picker. The two
# lists are separate so an example can be shown in one place but not the other.
WEBSITE_EXCLUDED = {
    "erc_issues.json": "ERC demonstration netlist used by CLI docs and tests",
    "layout_optimization.json": "layout optimization fixture used by tests",
}
PLAYGROUND_EXCLUDED = {
    "erc_issues.json": "ERC demonstration netlist used by CLI docs and tests",
    "layout_optimization.json": "layout optimization fixture used by tests",
}


def _quoted_strings(block: str) -> list[str]:
    return re.findall(r"""['"]([^'"]+)['"]""", block)


def _website_examples() -> set[str]:
    source = (ROOT / "website" / "scripts" / "copy-assets.mjs").read_text(encoding="utf-8")
    match = re.search(r"for \(const name of \[(.*?)\]\)", source, re.DOTALL)
    assert match, "website/scripts/copy-assets.mjs example list not found"
    return {name.removesuffix(".json") for name in _quoted_strings(match.group(1))}


def _playground_asset_examples() -> set[str]:
    source = (ROOT / "playground" / "scripts" / "copy-assets.mjs").read_text(encoding="utf-8")
    match = re.search(r"const exampleNames = \[(.*?)\];", source, re.DOTALL)
    assert match, "playground/scripts/copy-assets.mjs example list not found"
    return set(_quoted_strings(match.group(1)))


def _playground_ui_examples() -> set[str]:
    source = (ROOT / "playground" / "src" / "App.tsx").read_text(encoding="utf-8")
    match = re.search(r"const examples: Example\[\] = \[(.*?)\];", source, re.DOTALL)
    assert match, "playground/src/App.tsx example list not found"
    return set(re.findall(r"""id:\s*['"]([^'"]+)['"]""", match.group(1)))


def test_every_repository_example_is_published_or_explicitly_excluded():
    repository = {path.stem for path in EXAMPLES_DIR.glob("*.json")}
    targets = (
        (
            "website",
            WEBSITE_EXCLUDED,
            (("website/scripts/copy-assets.mjs", _website_examples()),),
        ),
        (
            "playground",
            PLAYGROUND_EXCLUDED,
            (
                ("playground/scripts/copy-assets.mjs", _playground_asset_examples()),
                ("playground/src/App.tsx", _playground_ui_examples()),
            ),
        ),
    )
    for target, excluded_names, locations in targets:
        excluded = {Path(name).stem for name in excluded_names}
        assert not excluded - repository, (
            f"{target} exclusion list references missing examples: {', '.join(sorted(excluded - repository))}"
        )
        published = repository - excluded
        for location, names in locations:
            missing = sorted(published - names)
            assert not missing, f"{location} is missing examples: {', '.join(missing)}"
            stale = sorted(names - repository)
            assert not stale, f"{location} references missing examples: {', '.join(stale)}"
            unexpectedly_included = sorted(names & excluded)
            assert not unexpectedly_included, (
                f"{location} includes {target}-excluded examples: {', '.join(unexpectedly_included)}"
            )
