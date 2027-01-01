"""Qt-free MicroPython functional simulator for ESP32 and Pico boards.

This is a MicroPython-level functional simulator, not cycle-accurate
Xtensa or RP2040 emulation. User code is ordinary Python executed in a
daemon thread against fake ``machine`` and ``time`` modules, so pin
levels, PWM duty, ADC readings, timers and printed output behave the way
MicroPython code expects, but instruction timing, interrupts, DMA and
peripheral registers are not modelled. Arduino C++ sketches are not
compiled or run here; only MicroPython-style Python is supported.

One shared core serves both boards. :class:`MicroPythonSimulator` takes
a board profile (``"esp32"`` or ``"pico"``); :class:`ESP32Simulator` is
a compatible subclass defaulting to the ESP32 profile. The board profile
changes pin naming (``GPIO2`` versus ``GP15`` and the Pico onboard
``Pin("LED")`` on GP25), the ADC channel form, and the reported CPU
frequency. :class:`CircuitBinding` connects an editor model to a
simulator: it pushes button and potentiometer inputs into the simulator
and reports LED, buzzer, servo, button and potentiometer states back to
the UI, following wires through resistor components.

PWM duty values are clamped to their valid range instead of raising.
This module must not import Qt or PySide6.
"""

from __future__ import annotations

import dataclasses
import math
import re
import sys
import threading
import time as _time
import types
from collections.abc import Callable
from typing import Any

__all__ = [
    "DEFAULT_ESP32_CODE",
    "DEFAULT_PICO_CODE",
    "CircuitBinding",
    "ESP32Simulator",
    "MicroPythonSimulator",
    "PicoSimulator",
    "PinState",
]

DEFAULT_ESP32_CODE = '''\
# ESP32 demo: fade an LED and watch a button.
# Wiring: GPIO2 -> resistor -> LED anode, LED cathode -> GND.
#         GPIO4 -> button -> GND (the internal pull-up holds it high).
from machine import Pin, PWM
import time

led = PWM(Pin(2), freq=1000)
button = Pin(4, Pin.IN, Pin.PULL_UP)

duty = 0
step = 32
last_button = button.value()
print("demo started, button is", last_button)

while True:
    led.duty(duty)
    duty += step
    if duty >= 1023 or duty <= 0:
        duty = max(0, min(1023, duty))
        step = -step
    pressed = button.value()
    if pressed != last_button:
        last_button = pressed
        print("button", "released" if pressed else "pressed")
    time.sleep_ms(30)
'''

DEFAULT_PICO_CODE = '''\
# Raspberry Pi Pico demo: blink the onboard LED and an external LED.
# Wiring: GP15 -> resistor -> LED anode, LED cathode -> GND.
#         GP14 -> button -> GND (the internal pull-up holds it high).
from machine import Pin
import time

onboard = Pin("LED", Pin.OUT)
external = Pin(15, Pin.OUT)
button = Pin(14, Pin.IN, Pin.PULL_UP)

last_button = button.value()
print("demo started, button is", last_button)

while True:
    onboard.on()
    external.on()
    time.sleep_ms(400)
    onboard.off()
    external.off()
    time.sleep_ms(400)
    pressed = button.value()
    if pressed != last_button:
        last_button = pressed
        print("button", "released" if pressed else "pressed")
'''

_BOARD_ALIASES = {
    "esp32": "esp32",
    "pico": "pico",
    "raspberry_pi_pico": "pico",
    "rp2040": "pico",
}
_BOARD_LABELS = {"esp32": "ESP32", "pico": "Pico"}
_BOARD_CPU_HZ = {"esp32": 240_000_000, "pico": 125_000_000}
# Component type in the editor model for each board profile.
_BOARD_COMPONENT_TYPES = {"esp32": "esp32", "pico": "raspberry_pi_pico"}

_TICKS_PERIOD = 1 << 30
_GPIO_NAME = re.compile(r"(?:GPIO|GP)([0-9]+)\Z", re.IGNORECASE)
# Board header pin names that map to a GPIO number without a numeric name.
_SPECIAL_BOARD_PINS = {"TX0": 1, "RX0": 3}
_GROUND_NET_NAMES = {"GND", "GROUND", "AGND", "0V"}
_POWER_NET_NAMES = {
    "3V3", "5V", "VIN", "VCC", "VBUS", "VSYS", "VDD",
    "+5V", "+3V3", "3.3V", "5.0V",
}
_GROUND_PIN_NAMES = {"GND", "AGND", "GROUND"}
_POWER_PIN_NAMES = {"3V3", "5V", "VIN", "VCC", "VBUS", "VSYS", "VDD"}
_DEVICE_KINDS = ("led", "buzzer", "servo", "button", "potentiometer")
# Pin roles per device kind, as candidate pin names in preference order.
_DEVICE_ROLES: dict[str, dict[str, tuple[str, ...]]] = {
    "led": {"a": ("a", "anode"), "b": ("b", "cathode")},
    "buzzer": {"a": ("a",), "b": ("b",)},
    "button": {"a": ("a",), "b": ("b",)},
    "potentiometer": {"a": ("a",), "b": ("b",), "w": ("w", "wiper")},
    "servo": {"sig": ("sig", "signal", "s", "pwm")},
}
_MAX_RESISTOR_HOPS = 8


@dataclasses.dataclass
class PinState:
    """Snapshot of one GPIO pin.

    ``mode`` is ``"in"``, ``"out"`` or None when the program has not
    configured the pin. ``value`` is the digital level 0 or 1 (for a PWM
    pin, 1 while the duty is above zero). ``pwm_duty`` is 0..1023 and
    ``pwm_freq`` is in Hz; both are None when PWM is not active.
    """

    mode: str | None = None
    value: int = 0
    pwm_duty: int | None = None
    pwm_freq: float | None = None


class _Stopped(BaseException):
    """Internal unwind for a stop request; not catchable as Exception."""


class _Reset(BaseException):
    """Internal unwind for machine.reset()."""


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _check_speed(speed: Any) -> float:
    if isinstance(speed, bool) or not isinstance(speed, (int, float)):
        raise ValueError(f"speed must be a positive number, got {speed!r}")
    speed = float(speed)
    if not math.isfinite(speed) or speed <= 0:
        raise ValueError(f"speed must be a positive number, got {speed!r}")
    return speed


def _check_gpio(gpio: Any) -> int:
    if isinstance(gpio, bool) or not isinstance(gpio, int) or gpio < 0:
        raise ValueError(f"gpio must be a non-negative int, got {gpio!r}")
    return gpio


class MicroPythonSimulator:
    """Run MicroPython-style code against fake machine and time modules.

    ``board`` is ``"esp32"`` (default) or ``"pico"``. ``speed`` scales
    sleeps and the virtual clock: at speed 10 a ``sleep_ms(100)`` takes
    about 10 ms of real time and ``ticks_ms`` advances 10x faster than
    the wall clock. ``on_output`` is an optional callable invoked from
    the simulator thread with each console line; it must be thread-safe
    (for example, hand the line to the UI thread) and must not block.
    """

    def __init__(
        self,
        board: str = "esp32",
        *,
        speed: float = 1.0,
        on_output: Callable[[str], None] | None = None,
    ) -> None:
        try:
            self._board = _BOARD_ALIASES[str(board).lower()]
        except KeyError:
            raise ValueError(
                f"Unknown board {board!r}; expected 'esp32' or 'pico'"
            ) from None
        self._speed = _check_speed(speed)
        self._on_output = on_output
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._output: list[str] = []
        self._print_buffer = ""
        self._last_error: str | None = None
        # UI-set inputs and ADC values survive across runs.
        self._inputs: dict[int, int] = {}
        self._adc: dict[int, int] = {}
        # Per-run state, reset by start().
        self._pin_states: dict[int, PinState] = {}
        self._pwm_u16: dict[int, int] = {}
        self._timers: set[Any] = set()
        # Virtual clock: base virtual seconds plus scaled real elapsed.
        self._vbase = 0.0
        self._vbase_real = _time.monotonic()

    # -- properties and simple accessors ------------------------------------

    @property
    def board(self) -> str:
        """The board profile, ``"esp32"`` or ``"pico"``."""
        return self._board

    @property
    def running(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    @property
    def last_error(self) -> str | None:
        """Formatted error from the last run, with the user line number."""
        with self._lock:
            return self._last_error

    @property
    def speed(self) -> float:
        with self._lock:
            return self._speed

    def set_speed(self, speed: float) -> None:
        """Set the speed factor; affects subsequent sleeps and ticks."""
        speed = _check_speed(speed)
        with self._lock:
            self._vbase = self._virtual_now_locked()
            self._vbase_real = _time.monotonic()
            self._speed = speed

    def _adopt_board(self, board: str) -> None:
        """Align the profile with a bound board; UI thread only.

        CircuitBinding calls this so binding a Pico board to a simulator
        created with the default profile still gives Pin("LED") and the
        other Pico behaviour. Refused while a program is running.
        """
        with self._lock:
            if board == self._board:
                return
            if self.running:
                raise ValueError(
                    f"Simulator is running {self._board} code; stop it "
                    f"before binding a {board} board"
                )
            self._board = board

    # -- lifecycle ------------------------------------------------------------

    def start(self, code: str) -> bool:
        """Run ``code`` in a daemon thread. False if already running.

        Pin states, pending output and the last error are reset; UI-set
        inputs and ADC values are kept.
        """
        if not isinstance(code, str):
            raise TypeError(f"code must be a string, got {type(code).__name__}")
        with self._lock:
            if self.running:
                return False
            self._pin_states = {}
            self._pwm_u16 = {}
            self._timers = set()
            self._output = []
            self._print_buffer = ""
            self._last_error = None
            self._stop_event = threading.Event()
            self._vbase = 0.0
            self._vbase_real = _time.monotonic()
            stop_event = self._stop_event
            thread = threading.Thread(
                target=self._run,
                args=(code, stop_event),
                name=f"micropython-sim-{self._board}",
                daemon=True,
            )
            self._thread = thread
        thread.start()
        return True

    def stop(self) -> None:
        """Request a stop; safe to call when not running.

        Interrupts sleeps immediately and busy loops on the next traced
        user-code line. Use :meth:`join` to wait for the thread to end.
        """
        with self._lock:
            if not self.running:
                return
            self._stop_event.set()
            timers = list(self._timers)
        for timer in timers:
            timer._deactivate()

    def join(self, timeout: float | None = None) -> bool:
        """Wait for the program thread; True if it has finished."""
        thread = self._thread
        if thread is None:
            return True
        thread.join(timeout)
        return not thread.is_alive()

    def drain_output(self) -> list[str]:
        """Console lines since the last drain, oldest first."""
        with self._lock:
            lines = self._output
            self._output = []
            return lines

    # -- UI-side pin access ---------------------------------------------------

    def set_input(self, gpio: int, level: int) -> None:
        """Set the level an input pin reads; kept across runs."""
        gpio = _check_gpio(gpio)
        if isinstance(level, bool):
            level = int(level)
        if level not in (0, 1):
            raise ValueError(f"level must be 0 or 1, got {level!r}")
        with self._lock:
            self._inputs[gpio] = level
            state = self._ensure_state_locked(gpio)
            if state.mode != "out":
                state.value = level

    def set_adc(self, gpio: int, raw: int) -> None:
        """Set the raw ADC reading (0..4095, clamped); kept across runs."""
        gpio = _check_gpio(gpio)
        raw = int(_clamp(int(raw), 0, 4095))
        with self._lock:
            self._adc[gpio] = raw

    def pin_state(self, gpio: int) -> PinState:
        """A copy of one pin's state; untouched pins report defaults."""
        gpio = _check_gpio(gpio)
        with self._lock:
            state = self._pin_states.get(gpio)
            if state is None:
                return PinState(value=self._inputs.get(gpio, 0))
            return dataclasses.replace(state)

    def pin_states(self) -> dict[int, PinState]:
        """Copies of the states of every pin touched so far."""
        with self._lock:
            return {
                gpio: dataclasses.replace(state)
                for gpio, state in sorted(self._pin_states.items())
            }

    # -- console --------------------------------------------------------------

    def _emit(self, line: str) -> None:
        with self._lock:
            self._output.append(line)
        callback = self._on_output
        if callback is not None:
            try:
                callback(line)
            except Exception:
                # A broken UI callback must not kill the simulated program.
                pass

    def _print(self, *args: Any, sep: str = " ", end: str = "\n",
               flush: bool = False) -> None:
        text = sep.join(str(arg) for arg in args) + end
        with self._lock:
            self._print_buffer += text
            lines = self._print_buffer.split("\n")
            self._print_buffer = lines.pop()
        for line in lines:
            self._emit(line)

    def _flush_print_buffer(self) -> None:
        with self._lock:
            rest = self._print_buffer
            self._print_buffer = ""
        if rest:
            self._emit(rest)

    # -- virtual clock and sleeping -------------------------------------------

    def _virtual_now_locked(self) -> float:
        return self._vbase + (_time.monotonic() - self._vbase_real) * self._speed

    def _virtual_now(self) -> float:
        with self._lock:
            return self._virtual_now_locked()

    def _sleep_virtual(self, seconds: float, stop_event: threading.Event) -> None:
        if seconds < 0:
            raise ValueError("sleep length must be non-negative")
        if stop_event.is_set():
            raise _Stopped()
        if seconds == 0:
            return
        with self._lock:
            speed = self._speed
        if stop_event.wait(seconds / speed):
            raise _Stopped()

    # -- pin state helpers (simulator thread and UI thread) --------------------

    def _ensure_state_locked(self, gpio: int) -> PinState:
        state = self._pin_states.get(gpio)
        if state is None:
            state = PinState(value=self._inputs.get(gpio, 0))
            self._pin_states[gpio] = state
        return state

    def _read_input(self, gpio: int, pull: int | None) -> int:
        with self._lock:
            if gpio in self._inputs:
                level = self._inputs[gpio]
            elif pull == _PULL_UP:
                level = 1
            else:
                # PULL_DOWN and no pull both read 0 by default.
                level = 0
            state = self._ensure_state_locked(gpio)
            if state.mode == "in":
                state.value = level
            return level

    def _write_pin(self, gpio: int, level: int) -> None:
        with self._lock:
            state = self._ensure_state_locked(gpio)
            state.mode = "out"
            state.value = 1 if level else 0
            state.pwm_duty = None
            state.pwm_freq = None
            self._pwm_u16.pop(gpio, None)

    def _set_pwm(self, gpio: int, *, duty: int | None = None,
                 duty_u16: int | None = None,
                 freq: float | None = None) -> PinState:
        with self._lock:
            state = self._ensure_state_locked(gpio)
            state.mode = "out"
            if state.pwm_duty is None:
                state.pwm_duty = 0
                self._pwm_u16[gpio] = 0
            if state.pwm_freq is None:
                state.pwm_freq = 1000.0
            if freq is not None:
                if freq <= 0:
                    raise ValueError(f"PWM freq must be positive, got {freq!r}")
                state.pwm_freq = float(freq)
            if duty is not None:
                duty = int(_clamp(int(duty), 0, 1023))
                state.pwm_duty = duty
                self._pwm_u16[gpio] = round(duty * 65535 / 1023)
            if duty_u16 is not None:
                duty_u16 = int(_clamp(int(duty_u16), 0, 65535))
                self._pwm_u16[gpio] = duty_u16
                state.pwm_duty = round(duty_u16 * 1023 / 65535)
            state.value = 1 if state.pwm_duty else 0
            return dataclasses.replace(state)

    def _clear_pwm(self, gpio: int) -> None:
        with self._lock:
            state = self._ensure_state_locked(gpio)
            state.pwm_duty = None
            state.pwm_freq = None
            state.value = 0
            self._pwm_u16.pop(gpio, None)

    # -- program execution ------------------------------------------------------

    @property
    def _filename(self) -> str:
        return f"<{self._board}>"

    def _run(self, code: str, stop_event: threading.Event) -> None:
        label = _BOARD_LABELS[self._board]
        filename = self._filename
        self._emit(f"[{label}] program started")
        outcome = "finished"
        try:
            compiled = compile(code, filename, "exec")
            env = self._make_environment(stop_event)
            sys.settrace(self._make_tracer(stop_event, filename))
            try:
                exec(compiled, env)
            finally:
                sys.settrace(None)
        except _Stopped:
            outcome = "stopped"
        except _Reset:
            outcome = "reset"
        except BaseException as error:  # user code errors land here
            outcome = "error"
            message = self._format_error(error, filename)
            with self._lock:
                self._last_error = message
            self._flush_print_buffer()
            self._emit(message)
        finally:
            with self._lock:
                timers = list(self._timers)
            for timer in timers:
                timer._deactivate()
        self._flush_print_buffer()
        if outcome == "finished":
            self._emit(f"[{label}] program finished")
        elif outcome == "stopped":
            self._emit(f"[{label}] program stopped")
        elif outcome == "reset":
            self._emit(f"[{label}] machine.reset() called; program stopped")

    def _make_tracer(self, stop_event: threading.Event, filename: str):
        counter = [0]
        # Before Python 3.12 a loop written on one line, such as
        # "while True: pass", produces no repeated line events, so line
        # tracing alone can never interrupt it and the daemon thread
        # spins forever. Opcode events still fire on those versions.
        # They cost more per instruction, so newer versions keep the
        # cheaper line-only tracing.
        trace_opcodes = sys.version_info < (3, 12)

        def tracer(frame: Any, event: str, arg: Any):
            if frame.f_code.co_filename != filename:
                return None
            if trace_opcodes:
                frame.f_trace_opcodes = True
            if event == "line" or (trace_opcodes and event == "opcode"):
                counter[0] += 1
                if counter[0] % 64 == 0 and stop_event.is_set():
                    raise _Stopped()
            return tracer

        return tracer

    @staticmethod
    def _format_error(error: BaseException, filename: str) -> str:
        if isinstance(error, SyntaxError):
            line = error.lineno
            detail = error.msg or str(error)
            suffix = f" (line {line})" if line else ""
            return f"SyntaxError: {detail}{suffix}"
        line = None
        traceback = error.__traceback__
        while traceback is not None:
            if traceback.tb_frame.f_code.co_filename == filename:
                line = traceback.tb_lineno
            traceback = traceback.tb_next
        detail = str(error)
        text = f"{type(error).__name__}: {detail}" if detail else type(error).__name__
        if line is not None:
            text += f" (line {line})"
        return text

    def _make_environment(self, stop_event: threading.Event) -> dict[str, Any]:
        machine_module = self._make_machine_module(stop_event)
        time_module = self._make_time_module(stop_event)
        allowed = {"machine": machine_module, "time": time_module, "math": math}

        def restricted_import(name: str, globals: Any = None, locals: Any = None,
                              fromlist: Any = (), level: int = 0) -> Any:
            if level != 0 or name not in allowed:
                raise ImportError(
                    f"import of {name!r} is not available in the simulator; "
                    "only machine, time and math can be imported"
                )
            return allowed[name]

        builtins: dict[str, Any] = {
            "__import__": restricted_import,
            "__build_class__": __build_class__,
            "print": self._print,
            "range": range, "len": len, "int": int, "float": float,
            "str": str, "bool": bool, "list": list, "dict": dict,
            "tuple": tuple, "set": set, "frozenset": frozenset,
            "bytes": bytes, "bytearray": bytearray,
            "min": min, "max": max, "abs": abs, "round": round,
            "enumerate": enumerate, "zip": zip, "sum": sum,
            "sorted": sorted, "reversed": reversed,
            "isinstance": isinstance, "type": type, "object": object,
            "super": super, "property": property,
            "staticmethod": staticmethod, "classmethod": classmethod,
            "chr": chr, "ord": ord, "hex": hex, "bin": bin, "repr": repr,
            "divmod": divmod, "pow": pow, "iter": iter, "next": next,
            "any": any, "all": all, "map": map, "filter": filter,
            "callable": callable, "format": format,
            "Exception": Exception, "ValueError": ValueError,
            "TypeError": TypeError, "RuntimeError": RuntimeError,
            "IndexError": IndexError, "KeyError": KeyError,
            "AttributeError": AttributeError,
            "ZeroDivisionError": ZeroDivisionError,
            "ImportError": ImportError, "NameError": NameError,
            "StopIteration": StopIteration,
            "AssertionError": AssertionError,
            "NotImplementedError": NotImplementedError,
            "OverflowError": OverflowError, "OSError": OSError,
        }
        return {"__name__": "__main__", "__builtins__": builtins}

    # -- fake time module ---------------------------------------------------------

    def _make_time_module(self, stop_event: threading.Event) -> types.ModuleType:
        sim = self
        module = types.ModuleType("time")

        def sleep(seconds: float) -> None:
            sim._sleep_virtual(float(seconds), stop_event)

        def sleep_ms(ms: float) -> None:
            sim._sleep_virtual(float(ms) / 1000.0, stop_event)

        def sleep_us(us: float) -> None:
            sim._sleep_virtual(float(us) / 1_000_000.0, stop_event)

        def ticks_ms() -> int:
            return int(sim._virtual_now() * 1000) % _TICKS_PERIOD

        def ticks_us() -> int:
            return int(sim._virtual_now() * 1_000_000) % _TICKS_PERIOD

        def ticks_diff(a: int, b: int) -> int:
            return ((int(a) - int(b) + _TICKS_PERIOD // 2) % _TICKS_PERIOD
                    - _TICKS_PERIOD // 2)

        def ticks_add(t: int, delta: int) -> int:
            return (int(t) + int(delta)) % _TICKS_PERIOD

        def time_seconds() -> float:
            return sim._virtual_now()

        module.sleep = sleep  # type: ignore[attr-defined]
        module.sleep_ms = sleep_ms  # type: ignore[attr-defined]
        module.sleep_us = sleep_us  # type: ignore[attr-defined]
        module.ticks_ms = ticks_ms  # type: ignore[attr-defined]
        module.ticks_us = ticks_us  # type: ignore[attr-defined]
        module.ticks_diff = ticks_diff  # type: ignore[attr-defined]
        module.ticks_add = ticks_add  # type: ignore[attr-defined]
        module.time = time_seconds  # type: ignore[attr-defined]
        return module

    # -- fake machine module -------------------------------------------------------

    def _parse_pin_id(self, pin_id: Any) -> int:
        if isinstance(pin_id, bool):
            raise ValueError(f"Invalid pin id: {pin_id!r}")
        if isinstance(pin_id, int):
            return _check_gpio(pin_id)
        if isinstance(pin_id, str):
            text = pin_id.strip().upper()
            if text == "LED" and self._board == "pico":
                return 25
            match = _GPIO_NAME.fullmatch(text)
            if match:
                return int(match.group(1))
            if text.isdigit():
                return int(text)
            if text in _SPECIAL_BOARD_PINS:
                return _SPECIAL_BOARD_PINS[text]
        raise ValueError(f"Invalid pin id: {pin_id!r}")

    def _make_machine_module(self, stop_event: threading.Event) -> types.ModuleType:
        sim = self
        module = types.ModuleType("machine")

        class Pin:
            IN = _PIN_IN
            OUT = _PIN_OUT
            OPEN_DRAIN = _PIN_OPEN_DRAIN
            PULL_UP = _PULL_UP
            PULL_DOWN = _PULL_DOWN

            def __init__(self, id: Any, mode: int | None = None,
                         pull: int | None = None, value: int | None = None,
                         **_ignored: Any) -> None:
                self._gpio = sim._parse_pin_id(id)
                self._pull: int | None = None
                self.init(mode, pull, value=value)

            @property
            def gpio(self) -> int:
                return self._gpio

            def init(self, mode: int | None = None, pull: int | None = None,
                     value: int | None = None, **_ignored: Any) -> None:
                if pull is not None:
                    if pull not in (_PULL_UP, _PULL_DOWN):
                        raise ValueError(f"Invalid pull: {pull!r}")
                    self._pull = pull
                if mode is not None:
                    if mode not in (_PIN_IN, _PIN_OUT, _PIN_OPEN_DRAIN):
                        raise ValueError(f"Invalid pin mode: {mode!r}")
                    with sim._lock:
                        state = sim._ensure_state_locked(self._gpio)
                        state.mode = "in" if mode == _PIN_IN else "out"
                        if mode == _PIN_IN:
                            state.value = sim._read_input(self._gpio, self._pull)
                if value is not None:
                    sim._write_pin(self._gpio, int(value))

            def value(self, x: int | None = None) -> int | None:
                if x is None:
                    state = sim.pin_state(self._gpio)
                    if state.mode == "in":
                        return sim._read_input(self._gpio, self._pull)
                    return state.value
                sim._write_pin(self._gpio, int(x))
                return None

            def on(self) -> None:
                sim._write_pin(self._gpio, 1)

            def off(self) -> None:
                sim._write_pin(self._gpio, 0)

            def __repr__(self) -> str:
                return f"Pin({self._gpio})"

        class PWM:
            def __init__(self, pin: Any, freq: float | None = None,
                         duty: int | None = None,
                         duty_u16: int | None = None, **_ignored: Any) -> None:
                self._gpio = sim._pin_gpio(pin)
                sim._set_pwm(self._gpio, duty=duty, duty_u16=duty_u16, freq=freq)

            def init(self, freq: float | None = None, duty: int | None = None,
                     duty_u16: int | None = None) -> None:
                sim._set_pwm(self._gpio, duty=duty, duty_u16=duty_u16, freq=freq)

            def duty(self, x: int | None = None) -> int | None:
                """Get or set duty 0..1023; values are clamped."""
                if x is None:
                    state = sim.pin_state(self._gpio)
                    return state.pwm_duty if state.pwm_duty is not None else 0
                sim._set_pwm(self._gpio, duty=int(x))
                return None

            def duty_u16(self, x: int | None = None) -> int | None:
                """Get or set duty 0..65535; values are clamped."""
                if x is None:
                    with sim._lock:
                        return sim._pwm_u16.get(self._gpio, 0)
                sim._set_pwm(self._gpio, duty_u16=int(x))
                return None

            def freq(self, x: float | None = None) -> int | None:
                if x is None:
                    state = sim.pin_state(self._gpio)
                    freq = state.pwm_freq if state.pwm_freq is not None else 1000.0
                    return int(freq) if float(freq).is_integer() else freq  # type: ignore[return-value]
                sim._set_pwm(self._gpio, freq=float(x))
                return None

            def deinit(self) -> None:
                sim._clear_pwm(self._gpio)

        class ADC:
            ATTN_0DB = 0
            ATTN_2_5DB = 1
            ATTN_6DB = 2
            ATTN_11DB = 3
            WIDTH_9BIT = 9
            WIDTH_10BIT = 10
            WIDTH_11BIT = 11
            WIDTH_12BIT = 12

            def __init__(self, pin: Any, **_ignored: Any) -> None:
                # On the Pico, ADC(0), ADC(1) and ADC(2) are the channel
                # form for GP26, GP27 and GP28.
                if (sim._board == "pico" and isinstance(pin, int)
                        and not isinstance(pin, bool) and 0 <= pin <= 2):
                    self._gpio = 26 + pin
                else:
                    self._gpio = sim._pin_gpio(pin)

            def read(self) -> int:
                with sim._lock:
                    return sim._adc.get(self._gpio, 0)

            def read_u16(self) -> int:
                return round(self.read() * 65535 / 4095)

            def atten(self, *_args: Any) -> None:
                return None

            def width(self, *_args: Any) -> None:
                return None

        class Timer:
            PERIODIC = 1
            ONE_SHOT = 0

            def __init__(self, id: int = -1) -> None:
                self._id = id
                self._dead = threading.Event()
                self._thread: threading.Thread | None = None
                with sim._lock:
                    sim._timers.add(self)

            def init(self, period: float | None = None,
                     mode: int = 1, callback: Callable[[Any], None] | None = None,
                     freq: float | None = None, **_ignored: Any) -> None:
                if callback is None:
                    raise ValueError("Timer.init needs a callback")
                if period is None:
                    if not freq:
                        raise ValueError("Timer.init needs period or freq")
                    period = 1000.0 / float(freq)
                if period <= 0:
                    raise ValueError(f"Timer period must be positive, got {period!r}")
                self._deactivate()
                self._dead = threading.Event()
                dead = self._dead
                with sim._lock:
                    sim._timers.add(self)
                thread = threading.Thread(
                    target=self._loop,
                    args=(float(period) / 1000.0, mode, callback, dead),
                    name="micropython-sim-timer",
                    daemon=True,
                )
                self._thread = thread
                thread.start()

            def _loop(self, period_seconds: float, mode: int,
                      callback: Callable[[Any], None],
                      dead: threading.Event) -> None:
                while not dead.is_set() and not stop_event.is_set():
                    with sim._lock:
                        speed = sim._speed
                    # Wake promptly on deinit or stop via short slices,
                    # but measure against a deadline: counting slices
                    # stretches the period wherever a wait overshoots
                    # its timeout, as Windows waits do.
                    deadline = _time.monotonic() + period_seconds / speed
                    while True:
                        remaining = deadline - _time.monotonic()
                        if remaining <= 0:
                            break
                        if dead.wait(min(0.02, remaining)):
                            return
                        if stop_event.is_set():
                            return
                    if dead.is_set() or stop_event.is_set():
                        return
                    sys.settrace(sim._make_tracer(stop_event, sim._filename))
                    try:
                        callback(self)
                    except _Stopped:
                        return
                    except BaseException as error:
                        message = sim._format_error(error, sim._filename)
                        sim._emit(f"Timer callback error: {message}")
                    finally:
                        sys.settrace(None)
                    if mode == Timer.ONE_SHOT:
                        return

            def _deactivate(self) -> None:
                self._dead.set()

            def deinit(self) -> None:
                self._deactivate()

        def freq(x: int | None = None) -> int:
            return _BOARD_CPU_HZ[sim._board]

        def unique_id() -> bytes:
            return b"\x24\x0a\xc4\x00\x00\x00\x00\x01"

        def idle() -> None:
            sim._sleep_virtual(0.001, stop_event)

        def reset() -> None:
            raise _Reset()

        module.Pin = Pin  # type: ignore[attr-defined]
        module.PWM = PWM  # type: ignore[attr-defined]
        module.ADC = ADC  # type: ignore[attr-defined]
        module.Timer = Timer  # type: ignore[attr-defined]
        module.freq = freq  # type: ignore[attr-defined]
        module.unique_id = unique_id  # type: ignore[attr-defined]
        module.idle = idle  # type: ignore[attr-defined]
        module.reset = reset  # type: ignore[attr-defined]
        module.soft_reset = reset  # type: ignore[attr-defined]
        return module

    def _pin_gpio(self, pin: Any) -> int:
        gpio = getattr(pin, "_gpio", None)
        if isinstance(gpio, int):
            return gpio
        return self._parse_pin_id(pin)


# Pin constant values. Only distinctness matters to user code.
_PIN_IN = 0
_PIN_OUT = 1
_PIN_OPEN_DRAIN = 2
_PULL_UP = 3
_PULL_DOWN = 4


class ESP32Simulator(MicroPythonSimulator):
    """MicroPythonSimulator defaulting to the ESP32 board profile."""

    def __init__(self, *, speed: float = 1.0,
                 on_output: Callable[[str], None] | None = None,
                 board: str = "esp32") -> None:
        super().__init__(board, speed=speed, on_output=on_output)


class PicoSimulator(MicroPythonSimulator):
    """MicroPythonSimulator defaulting to the Pico board profile."""

    def __init__(self, *, speed: float = 1.0,
                 on_output: Callable[[str], None] | None = None) -> None:
        super().__init__("pico", speed=speed, on_output=on_output)


class CircuitBinding:
    """Bind one editor-model board to a simulator.

    ``board_id`` defaults to the first esp32 or raspberry_pi_pico
    component; ValueError is raised when there is no such component or
    the named component is not a board. If the simulator profile does
    not match the board and no program is running, the profile is
    aligned to the board. Call :meth:`refresh` after model edits;
    button and potentiometer changes refresh automatically. The binding
    is used from the UI thread only.
    """

    def __init__(self, model: Any, simulator: MicroPythonSimulator,
                 board_id: str | None = None) -> None:
        self._model = model
        self._sim = simulator
        components = {comp.id: comp for comp in model.components}
        if board_id is None:
            board = next(
                (comp for comp in model.components
                 if comp.type in _BOARD_COMPONENT_TYPES.values()),
                None,
            )
            if board is None:
                raise ValueError(
                    "Model has no esp32 or raspberry_pi_pico component to bind"
                )
            board_id = board.id
        else:
            board = components.get(board_id)
            if board is None:
                raise ValueError(f"Unknown board component: {board_id!r}")
            if board.type not in _BOARD_COMPONENT_TYPES.values():
                raise ValueError(
                    f"Component {board_id!r} is a {board.type}, not an "
                    "esp32 or raspberry_pi_pico board"
                )
        self.board_id = board_id
        self.board_type = board.type
        self._board = ("esp32" if board.type == "esp32" else "pico")
        self._buttons: dict[str, bool] = {}
        self._potentiometers: dict[str, float] = {}
        simulator._adopt_board(self._board)
        self.refresh()

    # -- UI inputs ---------------------------------------------------------------

    def set_button(self, cid: str, pressed: bool) -> None:
        self._require(cid, "button")
        self._buttons[cid] = bool(pressed)
        self.refresh()

    def button_pressed(self, cid: str) -> bool:
        return self._buttons.get(cid, False)

    def set_potentiometer(self, cid: str, position: float) -> None:
        self._require(cid, "potentiometer")
        self._potentiometers[cid] = float(_clamp(float(position), 0.0, 1.0))
        self.refresh()

    def potentiometer_position(self, cid: str) -> float:
        return self._potentiometers.get(cid, 0.5)

    def _require(self, cid: str, kind: str) -> None:
        for comp in self._model.components:
            if comp.id == cid:
                if comp.type != kind:
                    raise ValueError(
                        f"Component {cid!r} is a {comp.type}, not a {kind}"
                    )
                return
        raise ValueError(f"Unknown component: {cid!r}")

    # -- wiring analysis -----------------------------------------------------------

    def _analyze(self) -> dict[str, dict[str, Any]]:
        """Per-device wiring: GPIO numbers and ground/power reach per role."""
        components = {comp.id: comp for comp in self._model.components}
        nets = list(self._model.nets)
        net_of_pin: dict[str, int] = {}
        for index, net in enumerate(nets):
            for ref in net.pins:
                net_of_pin.setdefault(ref, index)

        def pin_names(comp: Any) -> tuple[str, ...]:
            names = getattr(comp, "pin_names", None)
            if names:
                return tuple(names)
            roles = _DEVICE_ROLES.get(comp.type, {})
            return tuple(candidates[0] for candidates in roles.values())

        def split_ref(ref: str) -> tuple[str, str]:
            owner, _, pin = ref.partition(".")
            return owner, pin

        # Classify each net as ground and/or power.
        net_ground = [False] * len(nets)
        net_power = [False] * len(nets)
        net_gpios: list[set[int]] = [set() for _ in nets]
        for index, net in enumerate(nets):
            name = str(net.name).strip().upper()
            if name in _GROUND_NET_NAMES:
                net_ground[index] = True
            if name in _POWER_NET_NAMES:
                net_power[index] = True
            for ref in net.pins:
                owner, pin = split_ref(ref)
                comp = components.get(owner)
                if comp is None:
                    continue
                if comp.type == "ground":
                    net_ground[index] = True
                if owner == self.board_id:
                    upper = pin.upper()
                    match = _GPIO_NAME.fullmatch(upper)
                    if match:
                        net_gpios[index].add(int(match.group(1)))
                    elif upper in _SPECIAL_BOARD_PINS:
                        net_gpios[index].add(_SPECIAL_BOARD_PINS[upper])
                    elif upper in _GROUND_PIN_NAMES:
                        net_ground[index] = True
                    elif upper in _POWER_PIN_NAMES:
                        net_power[index] = True

        # Nets joined by a resistor component are one walk step apart.
        resistor_links: dict[int, set[int]] = {i: set() for i in range(len(nets))}
        for comp in components.values():
            if comp.type != "resistor":
                continue
            linked = [
                net_of_pin[f"{comp.id}.{pin}"]
                for pin in pin_names(comp)
                if f"{comp.id}.{pin}" in net_of_pin
            ]
            for first in linked:
                for second in linked:
                    if first != second:
                        resistor_links[first].add(second)

        def reachable(start: int | None) -> set[int]:
            if start is None:
                return set()
            seen = {start}
            frontier = {start}
            for _hop in range(_MAX_RESISTOR_HOPS):
                nxt: set[int] = set()
                for index in frontier:
                    nxt.update(resistor_links[index])
                nxt -= seen
                if not nxt:
                    break
                seen.update(nxt)
                frontier = nxt
            return seen

        def role_info(comp: Any, candidates: tuple[str, ...]) -> dict[str, Any]:
            names = {pin.lower(): pin for pin in pin_names(comp)}
            pin = next((names[c] for c in candidates if c in names), None)
            if pin is None:
                return {"gpios": [], "ground": False, "power": False}
            reached = reachable(net_of_pin.get(f"{comp.id}.{pin}"))
            gpios: set[int] = set()
            for index in reached:
                gpios.update(net_gpios[index])
            return {
                "gpios": sorted(gpios),
                "ground": any(net_ground[i] for i in reached),
                "power": any(net_power[i] for i in reached),
            }

        devices: dict[str, dict[str, Any]] = {}
        for comp in self._model.components:
            if comp.type not in _DEVICE_KINDS:
                continue
            roles = {
                role: role_info(comp, candidates)
                for role, candidates in _DEVICE_ROLES[comp.type].items()
            }
            devices[comp.id] = {"kind": comp.type, "roles": roles}
        return devices

    @staticmethod
    def _connected(info: dict[str, Any]) -> bool:
        """True when the device's signal terminal reaches a board GPIO."""
        roles = info["roles"]
        if info["kind"] == "servo":
            return bool(roles["sig"]["gpios"])
        if info["kind"] == "potentiometer":
            return bool(roles["w"]["gpios"])
        return bool(roles["a"]["gpios"] or roles["b"]["gpios"])

    # -- pushing inputs --------------------------------------------------------------

    def refresh(self) -> None:
        """Recompute wiring and push button and potentiometer inputs."""
        for cid, info in self._analyze().items():
            if not self._connected(info):
                continue
            roles = info["roles"]
            if info["kind"] == "button":
                if roles["a"]["gpios"]:
                    gpio, other = roles["a"]["gpios"][0], roles["b"]
                else:
                    gpio, other = roles["b"]["gpios"][0], roles["a"]
                pressed = self.button_pressed(cid)
                if other["ground"]:
                    level = 0 if pressed else 1
                else:
                    # Power return, and the unclassified default, read
                    # high while pressed and low while released.
                    level = 1 if pressed else 0
                self._sim.set_input(gpio, level)
            elif info["kind"] == "potentiometer":
                gpio = roles["w"]["gpios"][0]
                position = self.potentiometer_position(cid)
                if roles["a"]["ground"] and roles["b"]["power"]:
                    position = 1.0 - position
                self._sim.set_adc(gpio, round(position * 4095))

    # -- device states -----------------------------------------------------------------

    def _drive_level(self, gpio: int) -> float:
        """Output level 0..1 of a GPIO: PWM duty fraction or digital level."""
        state = self._sim.pin_state(gpio)
        if state.mode != "out":
            return 0.0
        if state.pwm_duty is not None:
            return state.pwm_duty / 1023.0
        return float(state.value)

    def device_states(self) -> dict[str, dict[str, Any]]:
        """States of devices wired to this board, keyed by component id.

        Each entry has ``kind`` plus only the relevant keys:
        ``brightness`` 0..1 for an LED, ``on`` for a buzzer or button,
        ``angle`` in degrees or None for a servo, and ``position`` 0..1
        for a potentiometer. A Pico binding also reports a virtual
        onboard LED under ``"<board_id>.LED"`` with ``onboard`` True,
        driven by GP25.
        """
        states: dict[str, dict[str, Any]] = {}
        if self._board == "pico":
            states[f"{self.board_id}.LED"] = {
                "kind": "led",
                "brightness": self._drive_level(25),
                "onboard": True,
            }
        for cid, info in self._analyze().items():
            if not self._connected(info):
                continue
            roles = info["roles"]
            kind = info["kind"]
            if kind == "led":
                states[cid] = {"kind": kind,
                               "brightness": self._led_brightness(roles)}
            elif kind == "buzzer":
                gpio = (roles["a"]["gpios"] or roles["b"]["gpios"])[0]
                states[cid] = {"kind": kind,
                               "on": self._drive_level(gpio) > 0}
            elif kind == "servo":
                gpio = roles["sig"]["gpios"][0]
                state = self._sim.pin_state(gpio)
                angle: float | None = None
                if state.pwm_duty is not None and state.pwm_freq:
                    pulse_ms = state.pwm_duty / 1023.0 * 1000.0 / state.pwm_freq
                    angle = float(_clamp((pulse_ms - 1.0) * 180.0, 0.0, 180.0))
                states[cid] = {"kind": kind, "angle": angle}
            elif kind == "button":
                states[cid] = {"kind": kind, "on": self.button_pressed(cid)}
            elif kind == "potentiometer":
                states[cid] = {
                    "kind": kind,
                    "position": self.potentiometer_position(cid),
                }
        return states

    def _led_brightness(self, roles: dict[str, Any]) -> float:
        anode, cathode = roles["a"], roles["b"]
        if anode["gpios"] and cathode["gpios"]:
            level = (self._drive_level(anode["gpios"][0])
                     - self._drive_level(cathode["gpios"][0]))
            return float(_clamp(level, 0.0, 1.0))
        if anode["gpios"]:
            if cathode["power"] and not cathode["ground"]:
                # Anode driven against a power rail: reverse biased.
                return 0.0
            # Cathode to ground, or an unclassified return: active high.
            return self._drive_level(anode["gpios"][0])
        # Cathode driven by the GPIO. Anode on power (or unclassified,
        # assumed to be a supply return) means active low; anode on
        # ground can never light the LED.
        if anode["ground"] and not anode["power"]:
            return 0.0
        return 1.0 - self._drive_level(cathode["gpios"][0])
