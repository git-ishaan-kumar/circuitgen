"""Standalone HTML design report: export dispatch, Python API, and CLI."""
import copy
import json
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import pytest

from circuitgen import (
    CircuitError, ExportError, ImageOptions, PartMetadata, ReportOptions,
    SpiceOptions, encode_netlist, export_netlist, html_report, load_netlist,
)
from circuitgen._exports import resolve_format
from circuitgen.cli import main


@pytest.fixture
def led():
    return load_netlist("examples/led.json")


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.attrs = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.extend((tag, name, value) for name, value in attrs)


def _parse(document):
    collector = _Collector()
    collector.feed(document)
    collector.close()
    return collector


def test_report_contains_schematic_tables_erc_and_nets(led):
    document = html_report(led, title="LED driver", series="E24")

    assert document.startswith("<!doctype html>\n")
    assert "<title>LED driver</title>" in document
    assert "<h1>LED driver</h1>" in document
    assert "3 component(s)" in document and "3 net(s)" in document
    for heading in ("Schematic", "Components", "Bill of materials",
                    "Electrical rule checks", "Nets"):
        assert f"<h2>{heading}</h2>" in document
    # Embedded schematic is the regular inline SVG, not an image reference.
    assert '<div class="schematic"><svg ' in document
    assert "CircuitGen schematic</title>" in document
    # Component table with pin-to-net connections.
    assert '<th scope="row">R1</th><td>resistor</td><td>360 Ω</td>' in document
    assert "a &rarr; SUPPLY, b &rarr; LED_ANODE" in document
    # BOM keeps categories and the preferred-value suggestion.
    assert '<th scope="row">R1</th><td>Item</td>' in document
    assert "E24 suggestion: 360 Ω (+0%)" in document
    assert '<th scope="row">V1</th><td>Unknown</td><td>battery</td>' in document
    # Clean ERC result and the net list.
    assert "0 error(s), 0 warning(s), 0 info message(s)" in document
    assert "No issues detected by the implemented checks." in document
    assert '<th scope="row">LED_ANODE</th><td>2</td><td>R1.b, D1.a</td>' in document


def test_report_lists_erc_findings_with_severity_and_suggestion():
    document = html_report(load_netlist("examples/erc_issues.json"))

    assert "1 error(s)" in document
    assert "CONFLICTING_VOLTAGE_SOURCES" in document
    assert "OUTPUT_CONFLICT" in document
    assert "DANGLING_NET" in document
    assert 'class="severity sev-error">Error</span>' in document
    assert 'class="severity sev-warning">Warning</span>' in document
    assert "Avoid directly paralleling voltage sources" in document


def test_report_is_standalone_with_no_external_assets(led):
    document = html_report(led)
    parsed = _parse(document)

    assert not {"script", "link", "img", "iframe", "video", "audio",
                "source", "form", "a", "object", "embed"} & set(parsed.tags)
    # Nothing is loaded: no src/href anywhere, and the only URL-like text is
    # the SVG namespace identifier, which browsers never fetch.
    assert not [attr for attr in parsed.attrs if attr[1] in ("src", "href")]
    assert "url(" not in document and "@import" not in document
    assert document.count("http://") == 1
    assert 'xmlns="http://www.w3.org/2000/svg"' in document
    assert 'content="default-src \'none\'; style-src \'unsafe-inline\'"' in document
    assert document.count("<style>") == 2  # page CSS plus the schematic's own


def test_user_text_is_escaped_everywhere(led):
    led["components"][1]["value"] = '<script>1</script>'
    document = html_report(
        led,
        title='<script>alert("x")</script> & <b>bold</b>',
        metadata={"R1": PartMetadata(
            manufacturer='<img src=x onerror="alert(1)">',
            part_number='"><svg onload=alert(1)>',
        )},
    )

    assert "<script" not in document
    assert "<img" not in document
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; " \
           "&lt;b&gt;bold&lt;/b&gt;" in document
    assert "&lt;script&gt;1&lt;/script&gt;" in document
    assert "Manufacturer: &lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in document
    assert "Part number: &quot;&gt;&lt;svg onload=alert(1)&gt;" in document
    parsed = _parse(document)
    assert "script" not in parsed.tags and "img" not in parsed.tags
    assert not [attr for attr in parsed.attrs if attr[1].startswith("on")]


def test_report_is_deterministic_and_does_not_mutate_input(led):
    original = copy.deepcopy(led)
    first = html_report(led, series="e24")
    assert first == html_report(led, series="E24")
    assert led == original


def test_custom_component_unconnected_pin_and_excluded_bom_row():
    data = {
        "components": [
            {"id": "V1", "type": "dc_source", "value": "5 V"},
            {"id": "U1", "type": "widget", "value": "W-1", "pins": ["VCC", "GND", "OUT"]},
            {"id": "G1", "type": "ground", "value": ""},
        ],
        "nets": [
            {"name": "POWER", "pins": ["V1.p", "U1.VCC"]},
            {"name": "RETURN", "pins": ["V1.n", "U1.GND", "G1.gnd"]},
        ],
    }
    document = html_report(data)

    assert "OUT &rarr; (unconnected)" in document
    assert '<th scope="row">V1</th><td>Excluded</td><td>dc_source</td>' in document
    assert "Ideal source" in document
    assert "UNVERIFIED_CUSTOM_PINOUT" in document


def test_minimal_circuit_report_has_footer_and_print_css():
    from circuitgen import __version__

    document = html_report({
        "components": [
            {"id": "V1", "type": "battery", "value": "9 V"},
            {"id": "R1", "type": "resistor", "value": "1 kΩ"},
        ],
        "nets": [
            {"name": "A", "pins": ["V1.p", "R1.a"]},
            {"name": "B", "pins": ["V1.n", "R1.b"]},
        ],
    })

    assert "2 component(s)" in document and "2 net(s)" in document
    assert '<div class="schematic"><svg ' in document
    assert f"Generated by CircuitGen {__version__}." in document
    assert "@media print" in document


def test_html_report_api_validation(led):
    with pytest.raises(CircuitError):
        html_report({"components": [], "nets": []})
    for kwargs in ({"title": ""}, {"title": "  "}, {"title": "x" * 201},
                   {"title": "bad\x07title"}, {"title": 3},
                   {"series": "E7"}, {"color": "red"}, {"optimize": "yes"},
                   {"metadata": {"R9": PartMetadata()}},
                   {"metadata": {"R1": {"manufacturer": "Acme"}}}):
        with pytest.raises(ValueError):
            html_report(led, **kwargs)


def test_encode_and_export_dispatch(led, tmp_path):
    assert resolve_format("html").extension == ".html"
    assert resolve_format("HTML", Path("report.HTML")).media_type == "text/html"

    result = encode_netlist(led, output_format="html",
                            report=ReportOptions(title="In memory"))
    assert result.output_format == "html"
    assert result.output_path is None
    assert result.content == html_report(led, title="In memory")

    path = tmp_path / "nested" / "report.html"
    saved = export_netlist(led, output=path)
    assert saved.output_path == path
    assert path.read_text(encoding="utf-8") == saved.content == html_report(led)
    with pytest.raises(ExportError) as error:
        export_netlist(led, output=path)
    assert error.value.diagnostic.code == "already_exists"
    with pytest.raises(ExportError) as error:
        export_netlist(led, output=tmp_path / "report.svg", output_format="html")
    assert error.value.diagnostic.code == "format_conflict"


def test_image_options_style_the_embedded_schematic(led):
    result = encode_netlist(led, output_format="html",
                            image=ImageOptions(color="336699"))
    assert "#336699" in result.content
    assert result.content == html_report(led, color="#336699")


@pytest.mark.parametrize("kwargs,field", [
    ({"report": ReportOptions(title="")}, "title"),
    ({"report": ReportOptions(title="x" * 201)}, "title"),
    ({"report": ReportOptions(series="E7")}, "series"),
    ({"report": ReportOptions(metadata=[])}, "metadata"),
    ({"report": {"title": "x"}}, None),
    ({"spice": SpiceOptions()}, None),
])
def test_invalid_html_options_are_rejected_before_drawing(led, kwargs, field):
    with patch("circuitgen._html_report.make_svg_from_netlist") as draw:
        with pytest.raises(ExportError) as error:
            encode_netlist(led, output_format="html", **kwargs)
    assert error.value.diagnostic.code == "invalid_option"
    assert error.value.diagnostic.field == field
    draw.assert_not_called()


def test_report_options_require_html_output(led):
    with pytest.raises(ExportError) as error:
        encode_netlist(led, output_format="svg", report=ReportOptions(title="Nope"))
    assert error.value.diagnostic.code == "invalid_option"


def test_invalid_netlist_is_an_export_diagnostic(led):
    led["nets"][0]["pins"].append("R1.missing")
    with pytest.raises(ExportError) as error:
        encode_netlist(led, output_format="html")
    assert error.value.diagnostic.code == "invalid_netlist"


def test_cli_export_html_with_title_series_and_color(tmp_path, capsys):
    path = tmp_path / "led.html"
    assert main(["export", "examples/led.json", "-o", str(path),
                 "--title", "LED driver", "--series", "E24",
                 "--color", "#336699", "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["ok"] is True and status["output_format"] == "html"
    document = path.read_text(encoding="utf-8")
    assert "<h1>LED driver</h1>" in document
    assert "E24 suggestion" in document and "#336699" in document


def test_cli_report_options_require_html_and_valid_title(tmp_path, capsys):
    assert main(["export", "examples/led.json", "-o", str(tmp_path / "led.svg"),
                 "--title", "Nope"]) == 1
    assert "ReportOptions require HTML output" in capsys.readouterr().err
    assert main(["export", "examples/led.json", "-o", str(tmp_path / "led.html"),
                 "--title", ""]) == 1
    assert "must not be empty" in capsys.readouterr().err
    assert not (tmp_path / "led.html").exists()


def test_cli_help_lists_html(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["export", "--help"])
    assert exit_info.value.code == 0
    help_text = capsys.readouterr().out
    assert "html" in help_text and "--title" in help_text and "--series" in help_text
