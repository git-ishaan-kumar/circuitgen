"""Tests for the Qt-free ESP32 and Pico MicroPython simulator."""

import time

import pytest

from circuitgen.desktop.editor_model import EditorModel
from circuitgen.desktop.esp32_sim import (
    DEFAULT_ESP32_CODE,
    DEFAULT_PICO_CODE,
    CircuitBinding,
    ESP32Simulator,
    MicroPythonSimulator,
    PinState,
)
from circuitgen.symbols import BUILTIN_SYMBOLS

HAS_BUTTON = "button" in BUILTIN_SYMBOLS
HAS_BUZZER = "buzzer" in BUILTIN_SYMBOLS
HAS_POTENTIOMETER = "potentiometer" in BUILTIN_SYMBOLS
HAS_SERVO = "servo" in BUILTIN_SYMBOLS
HAS_PICO = "raspberry_pi_pico" in BUILTIN_SYMBOLS


@pytest.fixture
def sim():
    simulator = ESP32Simulator(speed=20.0)
    yield simulator
    simulator.stop()
    assert simulator.join(2.0)


def wait_for(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


def run_to_finish(simulator, code, timeout=3.0):
    assert simulator.start(code)
    assert simulator.join(timeout)
    return simulator.drain_output()


def esp32_model():
    model = EditorModel()
    model.add_component("esp32", cid="ESP1")
    return model


def led_model():
    model = esp32_model()
    model.add_component("resistor", cid="R1")
    model.add_component("led", cid="LED1")
    model.connect("ESP1.GPIO2", "R1.a")
    model.connect("R1.b", "LED1.a")
    model.connect("LED1.b", "ESP1.GND")
    return model


# -- default code and construction -------------------------------------------


def test_default_code_compiles_and_mentions_pins():
    compile(DEFAULT_ESP32_CODE, "<esp32>", "exec")
    compile(DEFAULT_PICO_CODE, "<pico>", "exec")
    assert "GPIO2" in DEFAULT_ESP32_CODE
    assert "GPIO4" in DEFAULT_ESP32_CODE
    assert "GP15" in DEFAULT_PICO_CODE
    assert 'Pin("LED"' in DEFAULT_PICO_CODE
    assert "\u2014" not in DEFAULT_ESP32_CODE
    assert "\u2014" not in DEFAULT_PICO_CODE


def test_board_profiles_and_validation():
    assert ESP32Simulator().board == "esp32"
    assert MicroPythonSimulator().board == "esp32"
    assert MicroPythonSimulator(board="pico").board == "pico"
    assert MicroPythonSimulator(board="raspberry_pi_pico").board == "pico"
    with pytest.raises(ValueError):
        MicroPythonSimulator(board="arduino")
    with pytest.raises(ValueError):
        ESP32Simulator(speed=0)
    simulator = ESP32Simulator()
    with pytest.raises(ValueError):
        simulator.set_speed(-1)
    with pytest.raises(ValueError):
        simulator.set_input(2, 2)
    assert simulator.pin_state(2) == PinState()
    assert simulator.pin_states() == {}
    assert simulator.join(0.1) is True
    simulator.stop()  # safe when not running


def test_pin_state_returns_copies(sim):
    sim.set_input(4, 1)
    state = sim.pin_state(4)
    assert state.value == 1
    state.value = 0
    assert sim.pin_state(4).value == 1
    states = sim.pin_states()
    states[4].value = 0
    assert sim.pin_states()[4].value == 1


# -- basic execution -----------------------------------------------------------


def test_blink_toggles_gpio2(sim):
    code = (
        "from machine import Pin\n"
        "import time\n"
        "led = Pin(2, Pin.OUT)\n"
        "while True:\n"
        "    led.on()\n"
        "    time.sleep_ms(50)\n"
        "    led.off()\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(code)
    assert sim.running
    assert sim.start(code) is False  # already running
    seen = set()
    assert wait_for(lambda: seen.add(sim.pin_state(2).value) or seen == {0, 1})
    assert sim.pin_state(2).mode == "out"
    sim.stop()
    assert sim.join(2.0)
    assert not sim.running
    output = sim.drain_output()
    assert any("started" in line for line in output)
    assert any("stopped" in line for line in output)


def test_print_captured_and_on_output_callback():
    lines = []
    simulator = ESP32Simulator(speed=20.0, on_output=lines.append)
    try:
        output = run_to_finish(
            simulator, "print('hello', 42)\nprint('second', end='')\nprint(' line')\n"
        )
    finally:
        simulator.stop()
        simulator.join(2.0)
    assert "hello 42" in output
    assert "second line" in output
    assert lines == output
    assert simulator.drain_output() == []
    assert simulator.last_error is None


def test_restart_resets_pins_but_keeps_inputs(sim):
    sim.set_input(4, 1)
    sim.set_adc(34, 777)
    run_to_finish(sim, "from machine import Pin\nPin(2, Pin.OUT).on()\n")
    assert sim.pin_state(2).value == 1
    output = run_to_finish(
        sim,
        "from machine import Pin, ADC\n"
        "print(Pin(4, Pin.IN).value(), ADC(Pin(34)).read())\n",
    )
    assert "1 777" in output
    assert sim.pin_state(2) == PinState()  # reset for the new run


def test_import_forms_and_math(sim):
    output = run_to_finish(
        sim,
        "import machine\n"
        "from time import sleep_ms\n"
        "from math import sqrt\n"
        "machine.Pin('GPIO2', machine.Pin.OUT).on()\n"
        "sleep_ms(10)\n"
        "print(int(sqrt(81)))\n",
    )
    assert "9" in output
    assert sim.pin_state(2).value == 1


# -- Pin, PWM, ADC ---------------------------------------------------------------


def test_pin_pull_defaults_and_set_input(sim):
    output = run_to_finish(
        sim,
        "from machine import Pin\n"
        "print(Pin(4, Pin.IN, Pin.PULL_UP).value())\n"
        "print(Pin(5, Pin.IN, Pin.PULL_DOWN).value())\n"
        "print(Pin(13, Pin.IN).value())\n",
    )
    assert output.count("1") >= 1
    assert output.count("0") >= 2
    sim.set_input(4, 0)
    output = run_to_finish(
        sim, "from machine import Pin\nprint(Pin(4, Pin.IN, Pin.PULL_UP).value())\n"
    )
    assert "0" in output
    assert sim.pin_state(4).mode == "in"
    assert sim.pin_state(4).value == 0


def test_pin_value_init_and_string_ids(sim):
    run_to_finish(
        sim,
        "from machine import Pin\n"
        "a = Pin('GPIO12', Pin.OUT, value=1)\n"
        "b = Pin(13)\n"
        "b.init(Pin.OUT)\n"
        "b.value(1)\n"
        "print(a.value(), b.value())\n",
    )
    assert sim.pin_state(12).value == 1
    assert sim.pin_state(13).value == 1


def test_pwm_duty_freq_and_readback(sim):
    code = (
        "from machine import Pin, PWM\n"
        "import time\n"
        "pwm = PWM(Pin(2), freq=1000, duty=512)\n"
        "print(pwm.duty(), pwm.freq())\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(code)
    assert wait_for(lambda: sim.pin_state(2).pwm_duty == 512)
    state = sim.pin_state(2)
    assert state.mode == "out"
    assert state.pwm_freq == 1000.0
    assert state.value == 1
    sim.stop()
    assert sim.join(2.0)
    assert "512 1000" in sim.drain_output()


def test_pwm_duty_u16_scaling_clamp_and_deinit(sim):
    output = run_to_finish(
        sim,
        "from machine import Pin, PWM\n"
        "pwm = PWM(Pin(2), freq=50)\n"
        "pwm.duty_u16(32768)\n"
        "print(pwm.duty(), pwm.duty_u16())\n"
        "pwm.duty(5000)\n"
        "print(pwm.duty())\n"
        "pwm.duty(-5)\n"
        "print(pwm.duty())\n",
    )
    assert "512 32768" in output
    assert "1023" in output
    assert "0" in output
    run_to_finish(
        sim,
        "from machine import Pin, PWM\n"
        "pwm = PWM(Pin(2), freq=50, duty=100)\n"
        "pwm.deinit()\n",
    )
    state = sim.pin_state(2)
    assert state.pwm_duty is None
    assert state.pwm_freq is None
    assert state.value == 0


def test_digital_write_clears_pwm(sim):
    run_to_finish(
        sim,
        "from machine import Pin, PWM\n"
        "pin = Pin(2, Pin.OUT)\n"
        "PWM(pin, freq=1000, duty=512)\n"
        "pin.off()\n",
    )
    state = sim.pin_state(2)
    assert state.pwm_duty is None
    assert state.value == 0


def test_adc_read_and_read_u16(sim):
    sim.set_adc(34, 2048)
    output = run_to_finish(
        sim,
        "from machine import Pin, ADC\n"
        "adc = ADC(Pin(34))\n"
        "adc.atten(ADC.ATTN_11DB)\n"
        "adc.width(ADC.WIDTH_12BIT)\n"
        "print(adc.read(), adc.read_u16())\n",
    )
    assert "2048 32776" in output
    sim.set_adc(34, 99999)  # clamped
    output = run_to_finish(
        sim, "from machine import Pin, ADC\nprint(ADC(Pin(34)).read())\n"
    )
    assert "4095" in output


def test_machine_misc_and_reset(sim):
    output = run_to_finish(
        sim,
        "import machine\n"
        "print(machine.freq())\n"
        "print(len(machine.unique_id()))\n"
        "machine.idle()\n"
        "print('before reset')\n"
        "machine.reset()\n"
        "print('after reset')\n",
    )
    assert "240000000" in output
    assert "8" in output
    assert "before reset" in output
    assert "after reset" not in output
    assert any("reset" in line for line in output)
    assert sim.last_error is None
    assert not sim.running


# -- time ------------------------------------------------------------------------


def test_ticks_advance_with_virtual_clock(sim):
    # Run at speed 1 so scheduler delay is not multiplied into the
    # virtual elapsed time. At the fixture speed of 20, a 100 ms
    # overshoot on a loaded or coarse-timer platform (Windows waits
    # round up to about 15 ms) would read as 2000 virtual ms.
    sim.set_speed(1.0)
    output = run_to_finish(
        sim,
        "import time\n"
        "start = time.ticks_ms()\n"
        "time.sleep_ms(100)\n"
        "print(time.ticks_diff(time.ticks_ms(), start))\n"
        "print(time.ticks_add(10, 5), time.ticks_diff(5, 10))\n",
    )
    elapsed = int(output[-3])
    assert 100 <= elapsed < 1000
    assert "15 -5" in output


def test_stop_interrupts_long_sleep(sim):
    sim.set_speed(1.0)
    assert sim.start("import time\nprint('sleeping')\ntime.sleep(60)\n")
    assert wait_for(lambda: any("sleeping" in line for line in sim.drain_output()))
    started = time.monotonic()
    sim.stop()
    assert sim.join(2.0)
    assert time.monotonic() - started < 2.0
    assert not sim.running


@pytest.mark.parametrize(
    "code",
    [
        "while True:\n    pass\n",
        # One-line loops emit no repeated line events before Python
        # 3.12, so stopping them needs opcode tracing there. Keep both
        # the module-level and the in-function forms covered.
        "while True: pass\n",
        "def spin():\n    while True: pass\nspin()\n",
        "x = 0\nwhile True:\n    x += 1\n",
    ],
)
def test_stop_interrupts_busy_loops(sim, code):
    assert sim.start(code)
    time.sleep(0.05)
    started = time.monotonic()
    sim.stop()
    assert sim.join(2.0)
    assert time.monotonic() - started < 2.0


# -- errors and sandbox ------------------------------------------------------------


def test_syntax_error_captured_with_line(sim):
    output = run_to_finish(sim, "x = 1\ndef broken(:\n")
    assert not sim.running
    assert sim.last_error is not None
    assert "SyntaxError" in sim.last_error
    assert "line 2" in sim.last_error
    assert any("SyntaxError" in line for line in output)


def test_runtime_error_captured_with_line(sim):
    output = run_to_finish(sim, "x = 1\ny = x + 1\nraise ValueError('boom')\n")
    assert not sim.running
    assert sim.last_error is not None
    assert "ValueError" in sim.last_error
    assert "boom" in sim.last_error
    assert "line 3" in sim.last_error
    assert any("boom" in line for line in output)


@pytest.mark.parametrize(
    "code",
    [
        "import os\n",
        "import sys\n",
        "from os import path\n",
        "import subprocess\n",
    ],
)
def test_disallowed_imports_rejected(sim, code):
    run_to_finish(sim, code)
    assert sim.last_error is not None
    assert "ImportError" in sim.last_error
    assert "machine, time and math" in sim.last_error
    assert "line 1" in sim.last_error


@pytest.mark.parametrize(
    "code",
    [
        "open('secret.txt')\n",
        "eval('1 + 1')\n",
        "exec('x = 1')\n",
        "input()\n",
    ],
)
def test_dangerous_builtins_unavailable(sim, code):
    run_to_finish(sim, code)
    assert sim.last_error is not None
    assert "NameError" in sim.last_error


def test_user_classes_and_comprehensions(sim):
    output = run_to_finish(
        sim,
        "class Counter:\n"
        "    def __init__(self):\n"
        "        self.n = 0\n"
        "    def bump(self):\n"
        "        self.n += 1\n"
        "        return self.n\n"
        "counter = Counter()\n"
        "print([counter.bump() for _ in range(3)], sum(range(5)))\n",
    )
    assert "[1, 2, 3] 10" in output


# -- Timer --------------------------------------------------------------------------


def test_timer_periodic_callback_fires(sim):
    code = (
        "from machine import Timer\n"
        "import time\n"
        "count = [0]\n"
        "def tick(timer):\n"
        "    count[0] += 1\n"
        "    print('tick', count[0])\n"
        "timer = Timer(0)\n"
        "timer.init(period=20, mode=Timer.PERIODIC, callback=tick)\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(code)
    lines = []

    def collect():
        lines.extend(sim.drain_output())
        return any("tick 3" in line for line in lines)

    assert wait_for(collect)
    sim.stop()
    assert sim.join(2.0)


def test_timer_one_shot_and_deinit(sim):
    # Poll for the callback instead of sleeping a fixed virtual time:
    # at speed 20 the 10 ms period and a 100 ms sleep are 0.5 ms and
    # 5 ms of real waiting, both below the roughly 15 ms granularity
    # of Windows waits, so their wake order is not guaranteed there.
    output = run_to_finish(
        sim,
        "from machine import Timer\n"
        "import time\n"
        "fired = []\n"
        "Timer(1).init(period=10, mode=Timer.ONE_SHOT,\n"
        "              callback=lambda t: fired.append(1))\n"
        "for _ in range(100):\n"
        "    if fired:\n"
        "        break\n"
        "    time.sleep_ms(5)\n"
        "print(len(fired))\n"
        "time.sleep_ms(100)\n"
        "print(len(fired))\n",
    )
    # Fired once, and the one-shot timer did not fire again.
    assert output.count("1") == 2


def test_timer_callback_exception_goes_to_console(sim):
    code = (
        "from machine import Timer\n"
        "import time\n"
        "def bad(timer):\n"
        "    raise RuntimeError('timer boom')\n"
        "Timer(0).init(period=10, mode=Timer.ONE_SHOT, callback=bad)\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(code)
    lines = []

    def collect():
        lines.extend(sim.drain_output())
        return any("timer boom" in line for line in lines)

    assert wait_for(collect)
    sim.stop()
    assert sim.join(2.0)


# -- CircuitBinding: LED --------------------------------------------------------------


def test_binding_led_active_high_and_pwm_brightness(sim):
    binding = CircuitBinding(led_model(), sim)
    assert binding.board_id == "ESP1"
    assert binding.device_states()["LED1"] == {"kind": "led", "brightness": 0.0}
    code = (
        "from machine import Pin\n"
        "import time\n"
        "Pin(2, Pin.OUT).on()\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(code)
    assert wait_for(
        lambda: binding.device_states()["LED1"]["brightness"] == 1.0
    )
    sim.stop()
    assert sim.join(2.0)

    pwm_code = (
        "from machine import Pin, PWM\n"
        "import time\n"
        "PWM(Pin(2), freq=1000, duty=512)\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(pwm_code)
    assert wait_for(
        lambda: binding.device_states()["LED1"]["brightness"] > 0.4
    )
    assert binding.device_states()["LED1"]["brightness"] == pytest.approx(
        512 / 1023, abs=0.01
    )
    sim.stop()
    assert sim.join(2.0)


def test_binding_led_active_low(sim):
    model = esp32_model()
    model.add_component("resistor", cid="R1")
    model.add_component("led", cid="LED1")
    model.connect("ESP1.3V3", "LED1.a")
    model.connect("LED1.b", "R1.a")
    model.connect("R1.b", "ESP1.GPIO2")
    binding = CircuitBinding(model, sim)
    code = (
        "from machine import Pin\n"
        "import time\n"
        "pin = Pin(2, Pin.OUT)\n"
        "pin.off()\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(code)
    assert wait_for(
        lambda: binding.device_states()["LED1"]["brightness"] == 1.0
    )
    sim.stop()
    assert sim.join(2.0)


def test_binding_requires_a_board(sim):
    model = EditorModel()
    model.add_component("resistor", cid="R1")
    with pytest.raises(ValueError):
        CircuitBinding(model, sim)
    model.add_component("esp32", cid="ESP1")
    with pytest.raises(ValueError):
        CircuitBinding(model, sim, board_id="R1")
    with pytest.raises(ValueError):
        CircuitBinding(model, sim, board_id="NOPE")
    binding = CircuitBinding(model, sim, board_id="ESP1")
    assert binding.device_states() == {}


def test_binding_unconnected_devices_omitted(sim):
    model = led_model()
    model.add_component("led", cid="LED2")  # placed but not wired
    binding = CircuitBinding(model, sim)
    assert "LED1" in binding.device_states()
    assert "LED2" not in binding.device_states()


# -- CircuitBinding: button, potentiometer, buzzer, servo ------------------------------


@pytest.mark.skipif(not HAS_BUTTON, reason="button type not in registry yet")
def test_binding_button_press_reaches_code(sim):
    model = esp32_model()
    model.add_component("button", cid="SW1")
    model.connect("ESP1.GPIO4", "SW1.a")
    model.connect("SW1.b", "ESP1.GND")
    binding = CircuitBinding(model, sim)
    assert binding.button_pressed("SW1") is False
    assert binding.device_states()["SW1"] == {"kind": "button", "on": False}
    code = (
        "from machine import Pin\n"
        "import time\n"
        "button = Pin(4, Pin.IN, Pin.PULL_UP)\n"
        "print('waiting', button.value())\n"
        "while button.value() == 1:\n"
        "    time.sleep_ms(5)\n"
        "print('pressed')\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(code)
    lines = []

    def collect(text):
        lines.extend(sim.drain_output())
        return any(text in line for line in lines)

    assert wait_for(lambda: collect("waiting 1"))
    binding.set_button("SW1", True)
    assert binding.button_pressed("SW1") is True
    assert binding.device_states()["SW1"]["on"] is True
    assert wait_for(lambda: collect("pressed"))
    assert sim.pin_state(4).value == 0
    binding.set_button("SW1", False)
    assert sim.pin_state(4).value == 1
    sim.stop()
    assert sim.join(2.0)


@pytest.mark.skipif(not HAS_BUTTON, reason="button type not in registry yet")
def test_binding_button_power_return(sim):
    model = esp32_model()
    model.add_component("button", cid="SW1")
    model.connect("ESP1.GPIO4", "SW1.a")
    model.connect("SW1.b", "ESP1.3V3")
    binding = CircuitBinding(model, sim)
    assert sim.pin_state(4).value == 0
    binding.set_button("SW1", True)
    assert sim.pin_state(4).value == 1


@pytest.mark.skipif(
    not HAS_POTENTIOMETER, reason="potentiometer type not in registry yet"
)
def test_binding_potentiometer_drives_adc(sim):
    model = esp32_model()
    model.add_component("potentiometer", cid="RV1")
    model.connect("ESP1.3V3", "RV1.a")
    model.connect("RV1.b", "ESP1.GND")
    model.connect("RV1.w", "ESP1.GPIO34")
    binding = CircuitBinding(model, sim)
    assert binding.potentiometer_position("RV1") == 0.5
    assert binding.device_states()["RV1"] == {
        "kind": "potentiometer",
        "position": 0.5,
    }
    binding.set_potentiometer("RV1", 0.25)
    assert binding.potentiometer_position("RV1") == 0.25
    output = run_to_finish(
        sim, "from machine import Pin, ADC\nprint(ADC(Pin(34)).read())\n"
    )
    assert str(round(0.25 * 4095)) in output
    binding.set_potentiometer("RV1", 2.0)  # clamped
    assert binding.potentiometer_position("RV1") == 1.0


@pytest.mark.skipif(
    not HAS_POTENTIOMETER, reason="potentiometer type not in registry yet"
)
def test_binding_potentiometer_inverted_wiring(sim):
    model = esp32_model()
    model.add_component("potentiometer", cid="RV1")
    model.connect("ESP1.GND", "RV1.a")
    model.connect("RV1.b", "ESP1.3V3")
    model.connect("RV1.w", "ESP1.GPIO34")
    binding = CircuitBinding(model, sim)
    binding.set_potentiometer("RV1", 0.25)
    output = run_to_finish(
        sim, "from machine import Pin, ADC\nprint(ADC(Pin(34)).read())\n"
    )
    assert str(round(0.75 * 4095)) in output


@pytest.mark.skipif(not HAS_BUZZER, reason="buzzer type not in registry yet")
def test_binding_buzzer_on_when_driven(sim):
    model = esp32_model()
    model.add_component("buzzer", cid="BZ1")
    model.connect("ESP1.GPIO12", "BZ1.a")
    model.connect("BZ1.b", "ESP1.GND")
    binding = CircuitBinding(model, sim)
    assert binding.device_states()["BZ1"] == {"kind": "buzzer", "on": False}
    code = (
        "from machine import Pin\n"
        "import time\n"
        "Pin(12, Pin.OUT).on()\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(code)
    assert wait_for(lambda: binding.device_states()["BZ1"]["on"] is True)
    sim.stop()
    assert sim.join(2.0)


@pytest.mark.skipif(not HAS_SERVO, reason="servo type not in registry yet")
def test_binding_servo_angle_from_pwm(sim):
    model = esp32_model()
    model.add_component("servo", cid="SV1")
    model.connect("ESP1.GPIO13", "SV1.SIG")
    model.connect("ESP1.3V3", "SV1.VCC")
    model.connect("ESP1.GND", "SV1.GND")
    binding = CircuitBinding(model, sim)
    assert binding.device_states()["SV1"] == {"kind": "servo", "angle": None}
    # 50 Hz period is 20 ms; a 1.5 ms pulse is duty 77 of 1023.
    code = (
        "from machine import Pin, PWM\n"
        "import time\n"
        "PWM(Pin(13), freq=50, duty=77)\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert sim.start(code)
    assert wait_for(
        lambda: binding.device_states()["SV1"]["angle"] is not None
    )
    assert binding.device_states()["SV1"]["angle"] == pytest.approx(90, abs=2)
    sim.stop()
    assert sim.join(2.0)


# -- Pico profile ---------------------------------------------------------------------


@pytest.fixture
def pico_sim():
    simulator = MicroPythonSimulator(board="pico", speed=20.0)
    yield simulator
    simulator.stop()
    assert simulator.join(2.0)


def test_pico_onboard_led_pin_name(pico_sim):
    code = (
        "from machine import Pin\n"
        "import time\n"
        "led = Pin('LED', Pin.OUT)\n"
        "led.on()\n"
        "Pin('GP15', Pin.OUT).on()\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert pico_sim.start(code)
    # Wait for both pins: GP15 is set on the line after the onboard
    # LED, so checking it as soon as GP25 lights races the thread.
    assert wait_for(
        lambda: pico_sim.pin_state(25).value == 1
        and pico_sim.pin_state(15).value == 1
    )
    assert pico_sim.pin_state(25).mode == "out"
    pico_sim.stop()
    assert pico_sim.join(2.0)


def test_pico_adc_channel_form(pico_sim):
    pico_sim.set_adc(26, 1234)
    pico_sim.set_adc(27, 2345)
    output = run_to_finish(
        pico_sim,
        "from machine import Pin, ADC\n"
        "print(ADC(0).read(), ADC(Pin(27)).read())\n",
    )
    assert "1234 2345" in output


def test_pico_cpu_frequency(pico_sim):
    output = run_to_finish(pico_sim, "import machine\nprint(machine.freq())\n")
    assert "125000000" in output


def test_esp32_rejects_led_pin_name(sim):
    run_to_finish(sim, "from machine import Pin\nPin('LED', Pin.OUT)\n")
    assert sim.last_error is not None
    assert "ValueError" in sim.last_error


@pytest.mark.skipif(not HAS_PICO, reason="raspberry_pi_pico type not in registry yet")
def test_pico_binding_led_and_onboard_state(pico_sim):
    model = EditorModel()
    model.add_component("raspberry_pi_pico", cid="PICO1")
    model.add_component("resistor", cid="R1")
    model.add_component("led", cid="LED1")
    model.connect("PICO1.GP15", "R1.a")
    model.connect("R1.b", "LED1.a")
    model.connect("LED1.b", "PICO1.GND")
    binding = CircuitBinding(model, pico_sim)
    assert binding.board_id == "PICO1"
    states = binding.device_states()
    assert states["PICO1.LED"] == {
        "kind": "led",
        "brightness": 0.0,
        "onboard": True,
    }
    code = (
        "from machine import Pin\n"
        "import time\n"
        "Pin('LED', Pin.OUT).on()\n"
        "Pin(15, Pin.OUT).on()\n"
        "while True:\n"
        "    time.sleep_ms(50)\n"
    )
    assert pico_sim.start(code)
    assert wait_for(
        lambda: binding.device_states()["LED1"]["brightness"] == 1.0
    )
    assert binding.device_states()["PICO1.LED"]["brightness"] == 1.0
    pico_sim.stop()
    assert pico_sim.join(2.0)


@pytest.mark.skipif(not HAS_PICO, reason="raspberry_pi_pico type not in registry yet")
def test_binding_aligns_simulator_board_profile():
    simulator = ESP32Simulator(speed=20.0)
    try:
        model = EditorModel()
        model.add_component("raspberry_pi_pico", cid="PICO1")
        binding = CircuitBinding(model, simulator)
        assert simulator.board == "pico"
        assert "PICO1.LED" in binding.device_states()
        output = run_to_finish(
            simulator,
            "from machine import Pin\nPin('LED', Pin.OUT).on()\n",
        )
        assert simulator.pin_state(25).value == 1
        assert output  # start and finish notices
    finally:
        simulator.stop()
        simulator.join(2.0)
