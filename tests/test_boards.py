"""Registered Raspberry Pi and ESP32 board symbols."""

import pytest

from circuitgen import bom, list_symbols, render, validate
from circuitgen._exports import ExportError, encode_netlist
from circuitgen.ai import PROMPT
from circuitgen.erc import REQUIRED_POWER_PINS, check_electrical_rules
from circuitgen.symbols import BUILTIN_SYMBOLS, get_symbol, make_symbol_svg
from circuitgen.values import format_component_value

RASPBERRY_PI_PINS = (
    ("3V3", "5V", "GND")
    + tuple(f"GPIO{i}" for i in range(2, 28))
    + ("ID_SD", "ID_SC")
)
ESP32_PINS = (
    "3V3", "GND", "VIN", "EN",
    "GPIO2", "GPIO4", "GPIO5", "GPIO12", "GPIO13", "GPIO14", "GPIO15",
    "GPIO16", "GPIO17", "GPIO18", "GPIO19", "GPIO21", "GPIO22", "GPIO23",
    "GPIO25", "GPIO26", "GPIO27", "GPIO32", "GPIO33", "GPIO34", "GPIO35",
    "GPIO36", "GPIO39", "TX0", "RX0",
)


def board_netlist(kind, value, gpio):
    return {
        "components": [
            {"id": "U1", "type": kind, "value": value},
            {"id": "R1", "type": "resistor", "value": "330 ohm"},
            {"id": "D1", "type": "led", "value": "red"},
        ],
        "nets": [
            {"name": "GPIO_OUT", "pins": [f"U1.{gpio}", "R1.a"]},
            {"name": "LED_IN", "pins": ["R1.b", "D1.a"]},
            {"name": "GND", "pins": ["D1.b", "U1.GND"]},
        ],
    }


@pytest.mark.parametrize(("kind", "expected"), [
    ("raspberry_pi", RASPBERRY_PI_PINS),
    ("esp32", ESP32_PINS),
])
def test_board_registry_has_exact_unique_pins(kind, expected):
    assert kind in BUILTIN_SYMBOLS
    assert kind in list_symbols()
    spec = get_symbol(kind)
    assert spec.shape == "ic"
    assert spec.pin_names == expected
    assert len(spec.pin_names) == len(set(spec.pin_names))
    # Power pins come first, on the left side of the rectangle.
    power = {"3V3", "5V", "GND", "VIN", "EN"} & set(expected)
    assert all(pin.x < 0 for pin in spec.pins if pin.name in power)


def test_board_pin_counts():
    assert len(RASPBERRY_PI_PINS) == 31
    assert len(ESP32_PINS) == 29


@pytest.mark.parametrize(("kind", "value", "gpio"), [
    ("raspberry_pi", "Raspberry Pi", "GPIO17"),
    ("esp32", "ESP32", "GPIO2"),
])
def test_board_led_circuit_validates_renders_and_passes_erc(kind, value, gpio):
    data = board_netlist(kind, value, gpio)

    result = validate(data)
    assert result.valid, result.errors
    assert result.electrical_report is not None
    assert result.electrical_report.errors == ()
    codes = {issue.code for issue in result.electrical_report.issues}
    assert "UNVERIFIED_CUSTOM_PINOUT" not in codes
    assert "UNCONNECTED_POWER_PIN" not in codes

    svg = render(data)
    assert isinstance(svg, str)
    assert f">{gpio}<" in svg
    for cid in ("U1", "R1", "D1"):
        assert cid in svg

    bom_result = bom(data)
    board_rows = [row for row in bom_result.items if row.kind == kind]
    assert len(board_rows) == 1
    assert [item.reference for item in board_rows[0].components] == ["U1"]
    assert kind not in {row.kind for row in bom_result.unknown}


@pytest.mark.parametrize(("kind", "expected"), [
    ("raspberry_pi", RASPBERRY_PI_PINS),
    ("esp32", ESP32_PINS),
])
def test_board_symbol_svg_contains_every_pin_name(kind, expected):
    svg = make_symbol_svg(kind, value=kind, cid="U1")
    for name in expected:
        assert f">{name}<" in svg


@pytest.mark.parametrize("kind", ["raspberry_pi", "esp32"])
def test_shorting_board_3v3_to_gnd_is_an_erc_error(kind):
    data = {
        "components": [
            {"id": "U1", "type": kind, "value": kind},
            {"id": "R1", "type": "resistor", "value": "1k"},
        ],
        "nets": [
            {"name": "SHORT", "pins": ["U1.3V3", "U1.GND", "R1.a"]},
            {"name": "OTHER", "pins": ["R1.b", "U1.GPIO2"]},
        ],
    }
    report = check_electrical_rules(data)
    assert "SHORTED_DEVICE_SUPPLY" in {issue.code for issue in report.errors}


def test_raspberry_pi_mixed_5v_and_3v3_rails_warn():
    data = {
        "components": [
            {"id": "U1", "type": "raspberry_pi", "value": "Raspberry Pi"},
            {"id": "R1", "type": "resistor", "value": "1k"},
        ],
        "nets": [
            {"name": "RAIL", "pins": ["U1.5V", "U1.3V3", "R1.a"]},
            {"name": "GND", "pins": ["R1.b", "U1.GND"]},
        ],
    }
    report = check_electrical_rules(data)
    assert "MIXED_POWER_RAILS" in {issue.code for issue in report.warnings}


def test_board_power_requirements_and_value_names():
    assert REQUIRED_POWER_PINS["raspberry_pi"] == ("GND",)
    assert REQUIRED_POWER_PINS["esp32"] == ("GND",)
    assert format_component_value("raspberry_pi", "raspberry pi") == "Raspberry Pi"
    assert format_component_value("esp32", "esp32") == "ESP32"


def test_ai_prompt_lists_both_boards():
    assert "raspberry_pi" in PROMPT
    assert "esp32" in PROMPT
    assert "GPIO2 through GPIO27" in PROMPT
    assert "ID_SD, ID_SC" in PROMPT
    assert "TX0, RX0" in PROMPT
    assert "GPIO32 through GPIO36, GPIO39" in PROMPT


@pytest.mark.parametrize(("kind", "value", "gpio"), [
    ("raspberry_pi", "Raspberry Pi", "GPIO17"),
    ("esp32", "ESP32", "GPIO2"),
])
def test_board_exports_follow_the_arduino_precedent(kind, value, gpio):
    data = board_netlist(kind, value, gpio)
    kicad = encode_netlist(data, output_format="kicad")
    assert kicad.output_format == "kicad"
    assert gpio in kicad.content

    # Like arduino_uno, a board has no SPICE model, so export asks for an
    # explicit subcircuit binding instead of inventing one.
    resistor_only = {
        "components": data["components"][:2],
        "nets": [
            {"name": "GPIO_OUT", "pins": [f"U1.{gpio}", "R1.a"]},
            {"name": "GND", "pins": ["R1.b", "U1.GND"]},
        ],
    }
    with pytest.raises(ExportError, match="subcircuit binding"):
        encode_netlist(resistor_only, output_format="spice")
