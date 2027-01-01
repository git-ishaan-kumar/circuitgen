"""Registered button, potentiometer, buzzer, servo, and Pico board types."""

import xml.etree.ElementTree as ET

import pytest

from circuitgen import bom, list_symbols, render, validate
from circuitgen._exports import ExportError, encode_netlist
from circuitgen.ai import PROMPT
from circuitgen.erc import (
    BYPASSABLE_PARTS,
    REQUIRED_POWER_PINS,
    TWO_TERMINAL_PARTS,
    check_electrical_rules,
)
from circuitgen.symbols import BUILTIN_SYMBOLS, get_symbol, make_symbol_svg
from circuitgen.values import format_component_value

EXPECTED_PINS = {
    "button": ("a", "b"),
    "potentiometer": ("a", "b", "w"),
    "buzzer": ("a", "b"),
    "servo": ("SIG", "VCC", "GND"),
}
PICO_PINS = (
    ("VBUS", "VSYS", "3V3", "3V3_EN", "ADC_VREF", "RUN", "GND")
    + tuple(f"GP{i}" for i in range(23))
    + ("GP26", "GP27", "GP28")
)


def esp32_io_netlist():
    # The registered esp32 symbol has no 5V pin, so the servo supply uses
    # VIN, the board pin tied to the 5 V rail.
    return {
        "components": [
            {"id": "U1", "type": "esp32", "value": "ESP32"},
            {"id": "SW1", "type": "button", "value": "momentary"},
            {"id": "RV1", "type": "potentiometer", "value": "10 kΩ"},
            {"id": "BZ1", "type": "buzzer", "value": "3.3 V"},
            {"id": "M1", "type": "servo", "value": "5 V"},
        ],
        "nets": [
            {"name": "BUZZER_DRIVE", "pins": ["U1.GPIO2", "BZ1.a"]},
            {"name": "BUTTON_IN", "pins": ["U1.GPIO4", "SW1.a"]},
            {"name": "SERVO_SIG", "pins": ["U1.GPIO13", "M1.SIG"]},
            {"name": "SERVO_5V", "pins": ["U1.VIN", "M1.VCC"]},
            {"name": "POT_TOP", "pins": ["U1.3V3", "RV1.a"]},
            {"name": "POT_WIPER", "pins": ["RV1.w", "U1.GPIO34"]},
            {"name": "GND", "pins": ["U1.GND", "BZ1.b", "SW1.b", "RV1.b", "M1.GND"]},
        ],
    }


@pytest.mark.parametrize(("kind", "expected"), sorted(EXPECTED_PINS.items()))
def test_io_registry_has_exact_unique_pins(kind, expected):
    assert kind in BUILTIN_SYMBOLS
    assert kind in list_symbols()
    spec = get_symbol(kind)
    assert spec.pin_names == expected
    assert len(spec.pin_names) == len(set(spec.pin_names))


def test_io_pin_geometry():
    pot = {pin.name: (pin.x, pin.y) for pin in get_symbol("potentiometer").pins}
    assert pot == {"a": (-2, 0), "b": (2, 0), "w": (0, 2)}

    servo = get_symbol("servo")
    assert servo.shape == "ic"
    assert all(pin.x < 0 for pin in servo.pins)
    assert [pin.y for pin in servo.pins] == [-1.0, 0.0, 1.0]

    for kind in ("button", "buzzer"):
        pins = {pin.name: (pin.x, pin.y) for pin in get_symbol(kind).pins}
        assert pins == {"a": (-2, 0), "b": (2, 0)}


@pytest.mark.parametrize("kind", sorted(EXPECTED_PINS))
def test_io_symbol_svg_contains_every_pin_name(kind):
    svg = make_symbol_svg(kind, value=kind, cid="X1")
    ET.fromstring(svg)
    for name in EXPECTED_PINS[kind]:
        assert f">{name}<" in svg


def test_esp32_io_circuit_validates_renders_and_passes_erc():
    data = esp32_io_netlist()

    result = validate(data)
    assert result.valid, result.errors
    assert result.electrical_report is not None
    assert result.electrical_report.errors == ()
    codes = {issue.code for issue in result.electrical_report.issues}
    assert "UNVERIFIED_CUSTOM_PINOUT" not in codes
    assert result.electrical_report.issues == ()

    svg = render(data)
    assert isinstance(svg, str)
    for cid in ("U1", "SW1", "RV1", "BZ1", "M1"):
        assert cid in svg
    for pin in ("GPIO2", "GPIO4", "GPIO13", "GPIO34", "SIG"):
        assert f">{pin}<" in svg


def test_esp32_io_circuit_bom_includes_all_four_parts():
    result = bom(esp32_io_netlist())
    rows = {row.kind: row for row in result.items}
    for kind, ref in (
        ("button", "SW1"),
        ("potentiometer", "RV1"),
        ("buzzer", "BZ1"),
        ("servo", "M1"),
    ):
        assert kind in rows
        assert [item.reference for item in rows[kind].components] == [ref]
        assert rows[kind].components[0].pins == EXPECTED_PINS[kind]
    assert result.unknown == ()


def test_io_erc_classification():
    assert {"button", "buzzer"} <= TWO_TERMINAL_PARTS
    assert "buzzer" in BYPASSABLE_PARTS
    assert "button" not in BYPASSABLE_PARTS
    assert REQUIRED_POWER_PINS["servo"] == ("VCC", "GND")
    assert "potentiometer" not in REQUIRED_POWER_PINS


@pytest.mark.parametrize(("kind", "bypassed"), [("buzzer", True), ("button", False)])
def test_only_buzzer_is_flagged_when_bypassed(kind, bypassed):
    data = {
        "components": [
            {"id": "X1", "type": kind, "value": "demo"},
            {"id": "R1", "type": "resistor", "value": "1k"},
        ],
        "nets": [
            {"name": "SAME", "pins": ["X1.a", "X1.b", "R1.a"]},
            {"name": "OTHER", "pins": ["R1.b"]},
        ],
    }
    codes = {issue.code for issue in check_electrical_rules(data).warnings}
    assert ("BYPASSED_COMPONENT" in codes) is bypassed


def test_io_value_units():
    assert format_component_value("button", "12 V") == "12 V"
    assert format_component_value("button", "50 mA") == "50 mA"
    assert format_component_value("buzzer", "3.3 V") == "3.3 V"
    assert format_component_value("buzzer", "30 mA") == "30 mA"
    assert format_component_value("potentiometer", "10000 ohm") == "10 kΩ"
    assert format_component_value("servo", "5 V") == "5 V"


def test_ai_prompt_lists_io_types_with_pins():
    for text in (
        "button",
        "buzzer: a (positive), b",
        "potentiometer: a, b, w (wiper)",
        "servo: SIG, VCC, GND",
    ):
        assert text in PROMPT


def test_io_exports_follow_the_generic_precedent():
    data = esp32_io_netlist()
    kicad = encode_netlist(data, output_format="kicad")
    assert kicad.output_format == "kicad"
    for pin in ("SIG", "VCC", "GPIO34"):
        assert pin in kicad.content

    # Like the board types, these parts have no SPICE model, so export asks
    # for an explicit subcircuit binding instead of inventing one.
    with pytest.raises(ExportError, match="subcircuit binding"):
        encode_netlist(data, output_format="spice")


def pico_led_netlist():
    return {
        "components": [
            {"id": "U1", "type": "raspberry_pi_pico", "value": "Raspberry Pi Pico"},
            {"id": "R1", "type": "resistor", "value": "330 ohm"},
            {"id": "D1", "type": "led", "value": "red"},
        ],
        "nets": [
            {"name": "GPIO_OUT", "pins": ["U1.GP15", "R1.a"]},
            {"name": "LED_IN", "pins": ["R1.b", "D1.a"]},
            {"name": "GND", "pins": ["D1.b", "U1.GND"]},
        ],
    }


def test_pico_registry_has_exact_unique_pins():
    assert "raspberry_pi_pico" in BUILTIN_SYMBOLS
    assert "raspberry_pi_pico" in list_symbols()
    spec = get_symbol("raspberry_pi_pico")
    assert spec.shape == "ic"
    assert spec.pin_names == PICO_PINS
    assert len(PICO_PINS) == 33
    assert len(spec.pin_names) == len(set(spec.pin_names))
    assert "GP23" not in spec.pin_names
    assert "GP24" not in spec.pin_names
    assert "GP25" not in spec.pin_names
    power = {"VBUS", "VSYS", "3V3", "3V3_EN", "ADC_VREF", "RUN", "GND"}
    assert all(pin.x < 0 for pin in spec.pins if pin.name in power)


def test_pico_led_circuit_validates_renders_and_passes_erc():
    data = pico_led_netlist()

    result = validate(data)
    assert result.valid, result.errors
    assert result.electrical_report is not None
    assert result.electrical_report.errors == ()
    codes = {issue.code for issue in result.electrical_report.issues}
    assert "UNVERIFIED_CUSTOM_PINOUT" not in codes
    assert "UNCONNECTED_POWER_PIN" not in codes
    assert result.electrical_report.issues == ()

    svg = render(data)
    assert ">GP15<" in svg
    for cid in ("U1", "R1", "D1"):
        assert cid in svg

    bom_result = bom(data)
    pico_rows = [row for row in bom_result.items if row.kind == "raspberry_pi_pico"]
    assert len(pico_rows) == 1
    assert [item.reference for item in pico_rows[0].components] == ["U1"]
    assert "raspberry_pi_pico" not in {row.kind for row in bom_result.unknown}


def test_pico_symbol_svg_and_metadata():
    svg = make_symbol_svg("raspberry_pi_pico", value="Raspberry Pi Pico", cid="U1")
    ET.fromstring(svg)
    for name in PICO_PINS:
        assert f">{name}<" in svg
    assert ">GP15<" in svg
    assert ">RUN<" in svg

    assert REQUIRED_POWER_PINS["raspberry_pi_pico"] == ("GND",)
    assert (
        format_component_value("raspberry_pi_pico", "raspberry pi pico")
        == "Raspberry Pi Pico"
    )
    assert "raspberry_pi_pico" in PROMPT
    assert "GP0 through GP22" in PROMPT
    assert "GP26 through GP28 (ADC0 through ADC2)" in PROMPT
    assert "GP25 is the onboard LED" in PROMPT
