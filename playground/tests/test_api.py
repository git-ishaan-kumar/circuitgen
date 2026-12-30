from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import circuitgen
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from api import index
from api.export import app as vercel_export_app
from api.render import app as vercel_render_app


ROOT = Path(__file__).resolve().parents[2]
CLIENT = TestClient(index.app)


def example(name: str = "led.json") -> dict:
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def body(netlist: dict | None = None, **extra) -> dict:
    return {"netlist": example() if netlist is None else netlist, **extra}


@pytest.mark.skipif(not hasattr(circuitgen, "bom"), reason="Requires the checkout BOM engine")
def test_bom_matches_shared_serializers():
    result = circuitgen.bom(example(), series="E24")
    response = CLIENT.post("/api/bom", json=body(series="E24"))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "bom": json.loads(circuitgen.bom_json(result)),
        "csv": circuitgen.bom_csv(result),
    }


@pytest.mark.parametrize("extra", [{"series": "E48"}, {"format": "svg"}, {"series": []}])
def test_bom_rejects_unsupported_options(extra):
    assert CLIENT.post("/api/bom", json=body(**extra)).status_code == 422


def test_render_returns_svg_erc_version_and_duration_without_saving():
    response = CLIENT.post("/api/render", json=body())

    assert response.status_code == 200
    result = response.json()
    assert result["svg"].startswith("<svg")
    assert result["electrical"]["summary"] == {"errors": 0, "warnings": 0, "info": 0}
    assert result["engine_version"] == index.__version__ == circuitgen.__version__
    assert result["duration_ms"] >= 0
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("function_path", ["/", "/render", "/api/render"])
def test_vercel_render_entrypoint_forwards_to_shared_fastapi_route(function_path):
    response = TestClient(vercel_render_app).post(function_path, json=body())

    assert response.status_code == 200
    assert response.json()["svg"].startswith("<svg")
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("function_path", ["/", "/export", "/api/export"])
def test_vercel_export_entrypoint_forwards_to_shared_fastapi_route(function_path):
    response = TestClient(vercel_export_app).post(function_path, json=body(format="svg"))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert response.content.startswith(b"<svg")


@pytest.mark.parametrize(
    ("output_format", "media_type", "signature"),
    [("svg", "image/svg+xml", b"<svg"),
     ("png", "image/png", b"\x89PNG\r\n\x1a\n"),
     ("pdf", "application/pdf", b"%PDF-")],
)
def test_export_returns_engine_output_as_attachment(output_format, media_type, signature):
    response = CLIENT.post("/api/export", json=body(format=output_format))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(media_type)
    assert response.headers["content-disposition"] == f'attachment; filename="netlist.{output_format}"'
    assert response.content.startswith(signature)


def test_render_reports_structural_errors_as_json():
    invalid = {"components": [], "nets": []}

    response = CLIENT.post("/api/render", json=body(invalid))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_netlist"
    assert response.json()["error"]["diagnostics"]


def test_erc_errors_are_reported_without_blocking_structurally_valid_render():
    shorted = {
        "components": [{"id": "U1", "type": "opamp", "value": "LM358"}],
        "nets": [
            {"name": "POWER", "pins": ["U1.V+", "U1.V-"]},
            {"name": "INP", "pins": ["U1.IN+"]},
            {"name": "INM", "pins": ["U1.IN-"]},
            {"name": "OUT", "pins": ["U1.OUT"]},
        ],
    }

    response = CLIENT.post("/api/render", json=body(shorted))

    assert response.status_code == 200
    assert response.json()["electrical"]["summary"]["errors"] == 1
    assert response.json()["svg"].startswith("<svg")


def test_erc_example_renders_with_its_electrical_findings():
    response = CLIENT.post("/api/render", json=body(example("erc_issues.json")))

    assert response.status_code == 200
    result = response.json()
    assert result["svg"].startswith("<svg")
    assert result["electrical"]["summary"] == {"errors": 1, "warnings": 7, "info": 0}
    assert any(
        issue["code"] == "CONFLICTING_VOLTAGE_SOURCES"
        for issue in result["electrical"]["issues"]
    )


@pytest.mark.parametrize(
    ("data", "status", "code"),
    [
        (b"{", 400, "invalid_json"),
        (b'{"netlist":NaN}', 400, "invalid_json"),
        (json.dumps(body(extra_field=True)).encode(), 422, "invalid_request"),
        (json.dumps(body(settings={"optimize": 1})).encode(), 422, "invalid_settings"),
        (json.dumps(body(settings={"wire_color": "red"})).encode(), 422, "invalid_settings"),
    ],
)
def test_request_errors_use_stable_json(data, status, code):
    response = CLIENT.post("/api/render", content=data, headers={"content-type": "application/json"})

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "traceback" not in response.text.lower()


def test_rejects_unsupported_content_type():
    response = CLIENT.post("/api/render", content="{}", headers={"content-type": "text/plain"})

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"


def test_request_body_limit_is_checked_before_json_parsing():
    response = CLIENT.post(
        "/api/render",
        content=b" " * (index.MAX_REQUEST_BYTES + 1),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


def test_component_and_pin_limits_are_enforced_before_structural_validation():
    too_many_components = {"components": [{}] * (index.MAX_COMPONENTS + 1), "nets": []}
    response = CLIENT.post("/api/render", json=body(too_many_components))
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "component_limit_exceeded"

    pins = [f"P{i}" for i in range(128)]
    too_many_pins = {
        "components": [{"id": f"X{i}", "type": "custom", "value": "x", "pins": pins}
                       for i in range(5)],
        "nets": [],
    }
    response = CLIENT.post("/api/render", json=body(too_many_pins))
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "pin_limit_exceeded"

    too_many_refs = {
        "components": [],
        "nets": [{"name": "N", "pins": ["bad"] * (index.MAX_PIN_REFERENCES + 1)}],
    }
    response = CLIENT.post("/api/render", json=body(too_many_refs))
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "pin_reference_limit_exceeded"


def test_invalid_export_format_is_rejected():
    response = CLIENT.post("/api/export", json=body(format="html"))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsupported_format"


def test_custom_appearance_is_applied_before_export():
    settings = {"background": "#FFFFFF", "component_color": "#123456"}

    response = CLIENT.post("/api/render", json=body(settings=settings))

    assert response.status_code == 200
    assert "#123456" in response.json()["svg"]
    assert '<rect width="100%" height="100%" fill="#FFFFFF"/>' in response.json()["svg"]


def test_default_and_transparent_svg_exports_have_no_background_rect():
    for settings in ({}, {"background": "transparent"}):
        response = CLIENT.post("/api/export", json=body(settings=settings, format="svg"))
        assert response.status_code == 200
        assert '<rect width="100%" height="100%"' not in response.text


def test_default_svg_export_uses_circuitgen_cli_black_ink():
    response = CLIENT.post("/api/export", json=body(format="svg"))

    assert response.status_code == 200
    assert ".wire{stroke:#000000;" in response.text
    assert ".symbol{stroke:#000000;" in response.text
    assert ".label{fill:#000000;" in response.text
    assert ".value{fill:#000000;" in response.text
    assert '<rect width="100%" height="100%"' not in response.text


@pytest.mark.parametrize("settings", [{}, {"background": "transparent"}])
def test_transparent_png_export_preserves_alpha(settings):
    response = CLIENT.post("/api/export", json=body(settings=settings, format="png"))

    assert response.status_code == 200
    with Image.open(BytesIO(response.content)) as image:
        rgba = image.convert("RGBA")
        assert rgba.getchannel("A").getextrema()[0] == 0
        assert rgba.getchannel("A").getextrema()[1] == 255


def test_default_png_export_has_transparent_background_and_black_ink():
    response = CLIENT.post("/api/export", json=body(format="png"))

    assert response.status_code == 200
    with Image.open(BytesIO(response.content)) as image:
        rgba = image.convert("RGBA")
        assert rgba.getchannel("A").getextrema()[0] == 0
        assert rgba.getchannel("A").getextrema()[1] == 255
        visible_pixels = [pixel[:3] for pixel in rgba.get_flattened_data() if pixel[3] > 0]
        assert visible_pixels
        assert set(visible_pixels) == {(0, 0, 0)}


def test_explicit_foreground_colors_are_retained_in_svg_and_png_exports():
    color = "#123456"
    settings = {
        "color": color,
        "component_color": color,
        "wire_color": color,
        "text_color": color,
        "background": "transparent",
    }
    svg_response = CLIENT.post("/api/export", json=body(settings=settings, format="svg"))
    assert svg_response.status_code == 200
    assert ".wire{stroke:#123456;" in svg_response.text
    assert ".symbol{stroke:#123456;" in svg_response.text
    assert ".label,.value,.pin,.mark{fill:#123456}" in svg_response.text

    png_response = CLIENT.post("/api/export", json=body(settings=settings, format="png"))
    assert png_response.status_code == 200
    with Image.open(BytesIO(png_response.content)) as image:
        rgba = image.convert("RGBA")
        assert rgba.getpixel((0, 0))[3] == 0
        opaque_pixels = [pixel[:3] for pixel in rgba.get_flattened_data() if pixel[3] == 255]
        assert opaque_pixels
        assert set(opaque_pixels) == {(0x12, 0x34, 0x56)}


def test_transparent_pdf_export_starts_from_svg_without_background_fill():
    settings = index._validate_settings({"background": "transparent"})
    result = index._render(example(), settings)

    assert '<rect width="100%" height="100%"' not in result.svg
    assert result.encode("pdf").startswith(b"%PDF-")


def test_custom_background_is_exported_as_solid_svg_and_png():
    color = "#123456"
    svg_response = CLIENT.post("/api/export", json=body(settings={"background": color}, format="svg"))
    assert svg_response.status_code == 200
    assert f'<rect width="100%" height="100%" fill="{color}"/>' in svg_response.text

    png_response = CLIENT.post("/api/export", json=body(settings={"background": color}, format="png"))
    assert png_response.status_code == 200
    with Image.open(BytesIO(png_response.content)) as image:
        rgba = image.convert("RGBA")
        assert rgba.getchannel("A").getextrema() == (255, 255)
        assert rgba.getpixel((0, 0)) == (0x12, 0x34, 0x56, 255)


def test_optimize_setting_is_forwarded_to_engine(monkeypatch):
    seen = {}
    report = SimpleNamespace(as_dict=lambda: {"ok": True, "summary": {}, "issues": []})

    def fake_render(netlist, **kwargs):
        seen.update(kwargs)
        return SimpleNamespace(svg="<svg></svg>", electrical_report=report)

    monkeypatch.setattr(index, "from_netlist", fake_render)
    response = CLIENT.post("/api/render", json=body(settings={"optimize": True}))

    assert response.status_code == 200
    assert seen["optimize"] is True
    assert seen["output"] is None


def test_render_response_size_cap_is_enforced(monkeypatch):
    report = SimpleNamespace(as_dict=lambda: {"ok": True, "summary": {}, "issues": []})
    monkeypatch.setattr(
        index,
        "from_netlist",
        lambda *args, **kwargs: SimpleNamespace(
            svg="x" * index.MAX_RENDER_RESPONSE_BYTES,
            electrical_report=report,
        ),
    )

    response = CLIENT.post("/api/render", json=body())

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "output_too_large"


def test_export_response_size_cap_is_enforced(monkeypatch):
    result = SimpleNamespace(
        svg="<svg></svg>",
        encode=lambda output_format: b"x" * (index.MAX_EXPORT_RESPONSE_BYTES + 1),
    )
    monkeypatch.setattr(index, "from_netlist", lambda *args, **kwargs: result)

    response = CLIENT.post("/api/export", json=body(format="pdf"))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "output_too_large"


def test_svg_values_are_xml_escaped_and_download_is_sandboxed():
    netlist = example()
    netlist["components"][0]["value"] = "<script>alert(1)</script>"

    response = CLIENT.post("/api/export", json=body(netlist, format="svg"))

    assert response.status_code == 200
    assert b"<script>" not in response.content
    assert b"&lt;script&gt;" in response.content
    assert "sandbox" in response.headers["content-security-policy"]


def test_render_failure_does_not_return_local_paths_or_exception_text(monkeypatch):
    def fail(*args, **kwargs):
        raise index.NetlistRenderError("Routing failed at C:\\private\\home\\secret.json\nretry", {})

    monkeypatch.setattr(index, "from_netlist", fail)

    response = CLIENT.post("/api/render", json=body())

    assert response.status_code == 422
    assert "C:\\private" not in response.text
    assert "[local path]" in response.text
    assert "\n" not in response.json()["error"]["diagnostics"][0]["message"]


def test_missing_required_export_field_is_json_error():
    response = CLIENT.post("/api/export", json=body())

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


@pytest.mark.parametrize("name,extension,media", [
    ("json", ".json", "application/json"),
    ("kicad", ".kicad_sch", "application/octet-stream"),
    ("spice", ".cir", "application/octet-stream"),
])
def test_netlist_download_matches_engine(name, extension, media, monkeypatch):
    data = example("rc_low_pass.json")
    options = {"reference_net": "RETURN", "ac_phase_degrees": {"V1": -45}}
    request = body(data, format=name)
    if name == "spice":
        request["spice"] = options
    monkeypatch.setattr(index, "_render", lambda *_: pytest.fail("Unexpected schematic render"))
    response = TestClient(vercel_export_app).post("/", json=request)
    assert response.status_code == 200
    assert response.headers["content-type"] == media
    assert response.headers["content-disposition"] == f'attachment; filename="netlist{extension}"'
    expected = circuitgen.encode_netlist(
        data, output_format=name, spice=circuitgen.SpiceOptions(**options) if name == "spice" else None,
    )
    assert response.content == expected.content.encode("utf-8")
    if name == "json":
        assert response.json() == data


@pytest.mark.parametrize("fields, code", [
    ({"format": "spice"}, "missing_field"),
    ({"format": "spice", "spice": {"reference_net": "other"}}, "invalid_reference"),
    ({"format": "spice", "spice": {"reference_net": "RETURN"}}, "missing_field"),
    ({"format": "spice", "spice": {"directives": ".include something"}}, "invalid_option"),
    ({"format": "spice", "spice": {"ac_phase_degrees": {"V1": True}}}, "invalid_option"),
    ({"format": "spice", "spice": {"ac_phase_degrees": {"V1": 10**400}}}, "invalid_option"),
    ({"format": "json", "spice": {}}, "invalid_request"),
    ({"format": "kicad", "settings": {"color": "#123456"}}, "invalid_settings"),
    ({"format": "json", "filename": "../other.json"}, "invalid_request"),
])
def test_engineering_request_errors(fields, code):
    response = CLIENT.post("/api/export", json=body(example("rc_low_pass.json"), **fields))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
    assert "content-disposition" not in response.headers


def test_preview_does_not_guarantee_spice_export():
    assert CLIENT.post("/api/render", json=body()).json()["netlist_exports"] is True
    response = CLIENT.post("/api/export", json=body(format="spice"))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "missing_model"
    assert "D1" in response.json()["error"]["message"]


def test_spice_warning_and_output_limit(monkeypatch):
    data = example("rc_low_pass.json")
    data["components"][1].update(type="capacitor", value="1 uF")
    request = body(data, format="spice", spice={"reference_net": "RETURN", "ac_phase_degrees": {"V1": 0}})
    response = CLIENT.post("/api/export", json=request)
    assert response.status_code == 200
    assert "No DC path" in response.headers["x-circuitgen-warnings"]
    monkeypatch.setattr(index, "MAX_EXPORT_RESPONSE_BYTES", 5)
    assert CLIENT.post("/api/export", json=request).json()["error"]["code"] == "output_too_large"


def test_release_transition_keeps_images_available(monkeypatch):
    monkeypatch.delattr(circuitgen, "encode_netlist")
    assert CLIENT.post("/api/render", json=body()).json()["netlist_exports"] is False
    assert CLIENT.post("/api/export", json=body(format="svg")).status_code == 200
    assert CLIENT.post("/api/export", json=body(format="kicad")).status_code == 503


@pytest.mark.parametrize("raw", [
    b'{"netlist":{},"format":"json","format":"spice"}',
    b'{"netlist":{"name":"\\ud800"},"format":"json"}',
    b'{"netlist":{"value":"\xff"},"format":"json"}',
])
def test_netlist_export_rejects_ambiguous_json(raw):
    response = CLIENT.post("/api/export", content=raw, headers={"content-type": "application/json"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_json"


def test_spice_rejects_directives_in_values():
    data = example("rc_low_pass.json")
    data["components"][1]["value"] = "1k .include other.cir"
    options = {"reference_net": "RETURN", "ac_phase_degrees": {"V1": 0}}
    response = CLIENT.post("/api/export", json=body(data, format="spice", spice=options))
    assert response.status_code == 422
    assert "content-disposition" not in response.headers
