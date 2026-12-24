"""Cross-format checks for the v1 engineering interchange fixture."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

import pytest

from circuitgen import ExportError, SpiceOptions, encode_netlist, export_netlist, load_netlist


FILTER = Path(__file__).parent / "fixtures" / "exports" / "v1" / "loaded_filter.json"
AC = SpiceOptions("RETURN", {"source": -45})


@pytest.mark.parametrize("name,extension", [
    ("json", ".json"), ("spice", ".cir"), ("kicad", ".kicad_sch"),
])
def test_interchange_from_saved_json(name, extension, tmp_path):
    source = load_netlist(FILTER)
    original = deepcopy(source)
    saved = tmp_path / "filter.json"
    export_netlist(source, output=saved)
    restored = load_netlist(saved)
    assert restored == original
    options = {"spice": AC} if name == "spice" else {}
    expected = encode_netlist(source, output_format=name, **options)
    output = tmp_path / f"résultat{extension}"
    actual = export_netlist(restored, output=output, **options)
    assert source == restored == original
    assert output.read_bytes() == expected.content.encode("utf-8")
    assert actual.device_map == expected.device_map
    assert actual.net_map == expected.net_map
    if name == "json":
        assert load_netlist(output) == original
        return

    assert set(actual.device_map) == {part["id"] for part in source["components"]}
    assert len({ref.casefold() for ref in actual.device_map.values()}) == len(source["components"])
    assert set(actual.net_map) == {net["name"] for net in source["nets"]}
    assert len(set(actual.net_map.values())) == len(source["nets"])


def test_spice_terminal_groups_and_values():
    source = load_netlist(FILTER)
    result = encode_netlist(source, output_format="spice", spice=AC)
    assert result.net_map["RETURN"] == "0"
    devices = {ref: cid for cid, ref in result.device_map.items()}
    nodes = {node: name for name, node in result.net_map.items()}
    expected = {net["name"]: sorted(net["pins"]) for net in source["nets"]}
    pins = {name: [] for name in expected}
    values = {"R1": Decimal("1600"), "r1": Decimal("10000"),
              "L1": Decimal("0.0022"), "C1": Decimal("1e-7")}
    lines = result.content.splitlines()
    assert lines[-1] == ".end"
    assert len(lines[1:-1]) == len(source["components"])
    for line in lines[1:-1]:
        ref, first, second, *params = line.split()
        cid = devices.pop(ref)
        if cid == "source":
            assert ref.startswith("V")
            assert params[:3] == ["DC", "0", "AC"]
            assert list(map(Decimal, params[3:])) == [1, -45]
            terminals = "pn"
        else:
            assert ref.startswith(cid[0].upper())
            assert list(map(Decimal, params)) == [values[cid]]
            terminals = "ab"
        for node, pin in zip((first, second), terminals):
            pins[nodes[node]].append(f"{cid}.{pin}")
    assert not devices
    assert {name: sorted(group) for name, group in pins.items()} == expected


@pytest.mark.parametrize("suffix", [".json", ".cir", ".kicad_sch"])
def test_bad_terminal_never_replaces_existing_export(tmp_path, suffix):
    source = load_netlist(FILTER)
    source["nets"][0]["pins"][0] = "source.unknown"
    dest = tmp_path / ("saved" + suffix)
    dest.write_bytes(b"previous")
    with pytest.raises(ExportError) as error:
        export_netlist(source, output=dest, overwrite=True, spice=AC if suffix == ".cir" else None)
    assert error.value.diagnostic.code == "invalid_netlist"
    assert dest.read_bytes() == b"previous"
