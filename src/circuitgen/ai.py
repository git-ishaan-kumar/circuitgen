"""Provider-independent natural-language-to-netlist translation for CircuitGen.

Custom components use explicit logical ``pins`` lists, not verified physical pinouts.
No third-party SDK is required; Python's standard library handles HTTP requests.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
import urllib.parse
import socket
import time
from dataclasses import dataclass
from typing import Any, Callable

from ._netlist_json import parse_json
from .engine import CircuitError, validate_model
from .credentials import resolve_api_key
from .electrical_design import (apply_design_corrections, check_design_targets,
                                explicit_component_values, preserve_explicit_values)
from .values import normalize_netlist_values

MAX_NETLIST_REPAIR_ATTEMPTS = 2


class NetlistGenerationError(CircuitError):
    """The provider returned a netlist that stayed invalid after repair attempts."""

    def __init__(self, message: str, netlist: dict[str, Any]):
        super().__init__(message)
        self.netlist = netlist


@dataclass(frozen=True)
class RequestDecision:
    status: str
    question: str = ""
    assumption: str = ""


class RequestDecisionError(CircuitError):
    def __init__(self, status: str):
        self.status = status
        message = ("CircuitGen only creates circuit schematics." if status == "out_of_scope"
                   else "CircuitGen cannot help create a circuit for that purpose.")
        super().__init__(message)


def decide_request(description: str) -> RequestDecision:
    """Handle only clear cases locally; leave uncertain intent to the provider."""
    if not isinstance(description, str) or not description.strip():
        raise CircuitError("Enter a circuit description.")
    lowered = description.casefold().strip()
    if (re.search(r"\b(?:bomb|explosive|detonator|electrocute|weapon trigger)\b", lowered)
            or re.search(r"\b(?:hurt|injure|kill)\s+(?:someone|people|a person)\b", lowered)):
        return RequestDecision("refused")
    if re.fullmatch(r"(?:tell me a joke|what is the weather|who won the game|write a poem)[?.! ]*", lowered):
        return RequestDecision("out_of_scope")
    if re.fullmatch(r"connect\s+([a-z]\d+)\s+(?:and|to)\s+([a-z]\d+)[.! ]*", lowered, re.I):
        return RequestDecision("needs_clarification", "How should these components connect?")
    if re.search(r"\b(?:resistor and (?:an? )?led|led and (?:an? )?resistor)\b.*\bsomehow\b", lowered):
        return RequestDecision("needs_clarification", "How should the resistor and LED connect?",
                               "Connect the resistor and LED in series.")
    return RequestDecision("ready")

_TERMINAL_REFERENCE_PATTERN = r"^[A-Za-z][A-Za-z0-9_]{0,31}\.[A-Za-z0-9_+\-]{1,24}$"
_NETLIST_NAME_PATTERN = r"^[A-Za-z][A-Za-z0-9_]{0,31}$"

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "components": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "pattern": _NETLIST_NAME_PATTERN},
                    "type": {"type": "string", "pattern": _NETLIST_NAME_PATTERN},
                    "value": {"type": "string"},
                    "pins": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["id", "type", "value"],
                "additionalProperties": False,
            },
        },
        "nets": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "pattern": _NETLIST_NAME_PATTERN,
                        "description": "A label for this net. It is not a component terminal reference.",
                    },
                    "pins": {
                        "type": "array",
                        "description": "Terminal references in componentID.pinName form. Never put a net name here.",
                        "items": {"type": "string", "pattern": _TERMINAL_REFERENCE_PATTERN},
                    },
                },
                "required": ["name", "pins"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["components", "nets"],
    "additionalProperties": False,
}

PROMPT = """You are an electrical netlist translator for CircuitGen.
Convert the user's educational circuit description into a complete JSON
netlist. Output only the JSON object; no diagrams, Python, SVG, or commentary.

REGISTERED COMPONENT TYPES (use these exact lowercase type strings):
- Two-terminal: resistor, capacitor, inductor, diode, led, switch, lamp,
  fuse, battery, dc_source, ac_source, current_source, button, buzzer.
- Three-/multi-terminal: npn, pnp, nmos, pmos, opamp, ne555, arduino_uno,
  raspberry_pi, esp32, raspberry_pi_pico, potentiometer, servo.
- Custom components: types not listed above are supported using an explicit
  component-level "pins" array (see below).

PIN NAMES FOR REGISTERED COMPONENTS:
- battery/dc_source/ac_source/current_source: p (positive), n (negative)
- resistor/capacitor/inductor/switch/lamp/fuse/button: a, b
- led/diode: a (anode), b (cathode)
- buzzer: a (positive), b
- potentiometer: a, b, w (wiper)
- servo: SIG, VCC, GND
- npn/pnp: B, C, E
- nmos/pmos: G, D, S
- opamp: IN+, IN-, OUT, V+, V-
- ne555: VCC, GND, TRIG, THRES, DISCH, RESET, CTRL, OUT
  (IMPORTANT: pin 6 is THRES, NEVER THRESH)
- arduino_uno: D0 through D13, A0 through A5, 3V3, 5V, VIN, GND, RESET
- raspberry_pi: 3V3, 5V, GND, GPIO2 through GPIO27, ID_SD, ID_SC
- esp32: 3V3, GND, VIN, EN, TX0, RX0, GPIO2, GPIO4, GPIO5,
  GPIO12 through GPIO19, GPIO21 through GPIO23, GPIO25 through GPIO27,
  GPIO32 through GPIO36, GPIO39
- raspberry_pi_pico: VBUS, VSYS, 3V3, 3V3_EN, ADC_VREF, RUN, GND,
  GP0 through GP22, GP26 through GP28 (ADC0 through ADC2). GP23 through
  GP25 are not on the header; GP25 is the onboard LED

CUSTOM COMPONENT RULES (CRITICAL):
1. If a component type is not registered, provide a "pins" array listing
   unique logical pin names for that component. Never omit this field.
2. Use the SAME case-sensitive pin names in the nets (e.g. S1.SDA).
3. Example generic I2C sensor:
   {"id":"S1","type":"i2c_sensor","value":"generic",
    "pins":["SDA","SCL","VCC","GND"]}
   These names are a logical interface for a user-described generic sensor;
   they are NOT a verified physical package pinout.
4. Pin names may contain letters, digits, underscore, + and - (1-24 chars).
   Keep component types lowercase with underscores, e.g. i2c_sensor.
5. For a *specific* unfamiliar IC/module whose pinout was not supplied,
   do not invent a real-world physical pinout. Use only the logical pins
   clearly specified by the user. Do not claim physical pin numbers.
6. Registered components normally omit "pins" because CircuitGen already
   knows them. If supplied, the list must match the registered pins exactly.

GENERAL NETLIST RULES:
1. Preserve explicitly requested components, values, and connections.
2. Assign a unique ID to every component and unique name to every net.
3. Each physical/logical pin may belong to AT MOST one net.
4. A net connects electrically identical nodes, potentially many pins.
5. Never create different nets for points directly wired together.
6. Never invent intermediate components or silently change a part's type.
7. Unused pins on multi-pin components may remain unconnected: do not
   invent connections simply to fill their pins.
8. Support series, parallel, bridges, feedback, transistors, and ICs.
9. Match polarity and directions, especially LED anode/cathode.
10. Return exactly "components" and "nets" at the top level.
11. Keep net names and terminal references separate: "name" labels a net;
    each item in "pins" must be a terminal reference in "componentID.pinName"
    form. A net name such as "NET_5V" is never a terminal reference.
12. Every referenced component ID must exist in "components", and each pin
    name must exist on that component: use the registered pin names above or
    the explicit custom component "pins" list. Do not guess or omit a pin.
13. Component IDs, component types, and net names must start with an ASCII
    letter, contain only ASCII letters, digits, or underscores, and be at most
    32 characters. Do not use hyphens, spaces, dots, or other punctuation.

ELECTRICAL DESIGN AND VALUE RULES:
1. Preserve the requested circuit and every explicit component value. Never
   silently replace a requested value. If a stated value conflicts with the
   requested operating point, retain it and do not call the design safe or
   verified. Existing deterministic checks report conflicts they can confirm.
2. For values that must be inferred, calculate and cross-check using the
   applicable principles: Ohm's law (V=IR), Kirchhoff's current and voltage
   laws, power (P=VI=I^2R=V^2/R), series and parallel relationships, voltage
   dividers, and RC/RL time constants. Check the result against component
   voltage, current, power, tolerance, and operating limits when those are
   supplied or reliably known. Do not invent datasheet ratings.
3. Choose realistic, commonly available values from a suitable preferred
   number series (E6, E12, E24, or E96); use the series precision appropriate
   to the design instead of listing every value. For a minimum current-limiting
   resistance, choose the next available standard value at or above that
   minimum. For other values, choose based on the actual design target and
   constraints; do not always round upward.
4. Write component units with standard symbols only: resistance is Ω
   (capital omega), capacitance F, inductance H, voltage V, current A, power W,
   frequency Hz, and time s. Do not spell out unit names. In resistor values,
   R is RKM notation for ohms or a decimal marker, never an SI prefix. Examples:
   470R means 470 Ω, 4R7 means 4.7 Ω, and 4k7 means 4.7 kΩ.
5. Check inferred values against the stated targets before returning the
   netlist. In particular, calculate series LED current from supply voltage,
   an explicit or clearly stated typical LED drop, and series resistance;
   calculate a divider output from the actual upper/lower connections as
   Vin*Rlower/(Rupper+Rlower), including resistor loading when present.
   For an RC filter driven from a divider, include the divider's Thevenin
   resistance when calculating cutoff: Rseen includes the divider resistance
   and any series resistor. Also check explicit RC/RL time-constant targets.
   If a deterministic check reports a mismatch, correct only inferred values,
   preserve the topology, and recalculate the connected circuit sections.
6. When a needed requirement is missing, use a reasonable conventional
   assumption if it still allows a useful design. If essential wiring or a
   required design target cannot be determined, use the clarification behavior
   requested by the caller. Do not describe an estimate as a simulation or
   guarantee of electrical safety.

EXAMPLE — Arduino Uno with custom I2C sensor:
{
 "components": [
   {"id":"U1","type":"arduino_uno","value":"Arduino Uno"},
   {"id":"S1","type":"i2c_sensor","value":"generic",
    "pins":["SDA","SCL","VCC","GND"]}
 ],
 "nets": [
   {"name":"SDA_LINE","pins":["U1.A4","S1.SDA"]},
   {"name":"SCL_LINE","pins":["U1.A5","S1.SCL"]},
   {"name":"VCC","pins":["U1.5V","S1.VCC"]},
   {"name":"GND","pins":["U1.GND","S1.GND"]}
 ]
}

User description:
"""

PROVIDERS: dict[str, dict[str, str]] = {
    "gemini": {"key": "GEMINI_API_KEY"},
    "openai": {"key": "OPENAI_API_KEY",
               "url": "https://api.openai.com/v1/chat/completions"},
    "anthropic": {"key": "ANTHROPIC_API_KEY",
                  "url": "https://api.anthropic.com/v1/messages"},
    "deepseek": {"key": "DEEPSEEK_API_KEY",
                 "url": "https://api.deepseek.com/chat/completions"},
    "groq": {"key": "GROQ_API_KEY",
             "url": "https://api.groq.com/openai/v1/chat/completions"},
    "mistral": {"key": "MISTRAL_API_KEY",
                "url": "https://api.mistral.ai/v1/chat/completions"},
    "xai": {"key": "XAI_API_KEY",
            "url": "https://api.x.ai/v1/chat/completions"},
    "openrouter": {"key": "OPENROUTER_API_KEY",
                   "url": "https://openrouter.ai/api/v1/chat/completions"},
    "together": {"key": "TOGETHER_API_KEY",
                 "url": "https://api.together.xyz/v1/chat/completions"},
    "fireworks": {"key": "FIREWORKS_API_KEY",
                  "url": "https://api.fireworks.ai/inference/v1/chat/completions"},
    "cerebras": {"key": "CEREBRAS_API_KEY",
                 "url": "https://api.cerebras.ai/v1/chat/completions"},
}

ALIASES = {"google": "gemini", "claude": "anthropic", "chatgpt": "openai", "grok": "xai"}

PROVIDER_DISPLAY_NAMES: dict[str, str] = {
    "gemini": "Google Gemini",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "deepseek": "DeepSeek",
    "groq": "Groq",
    "mistral": "Mistral",
    "xai": "xAI",
    "openrouter": "OpenRouter",
    "together": "Together AI",
    "fireworks": "Fireworks AI",
    "cerebras": "Cerebras",
}


def list_providers() -> list[str]:
    """Return supported provider identifiers."""
    return sorted(PROVIDERS)


class ClarificationRequired(CircuitError):
    """The provider needs more detail about the intended wiring."""

    def __init__(self, question: str, assumption: str = ""):
        super().__init__(question)
        self.question = question
        self.assumption = assumption


class ProviderRequestError(CircuitError):
    def __init__(self, message: str, *, status: int | None = None,
                 transient: bool = False, kind: str | None = None,
                 retry_after: float | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.transient = transient
        self.kind = kind or {
            401: "authentication", 402: "quota", 403: "access", 404: "model_unavailable",
            429: "rate_limit", 503: "temporary", 504: "timeout",
        }.get(status, "provider")
        self.retry_after = retry_after


def _http_failure(exc: urllib.error.HTTPError, provider: str) -> ProviderRequestError:
    status = exc.code
    try:
        body = json.loads(exc.read(4096).decode("utf-8"))
    except (ValueError, UnicodeError, OSError, AttributeError):
        body = {}
    finally:
        exc.close()
    details = body.get("error", {}) if isinstance(body, dict) else {}
    if not isinstance(details, dict):
        details = {}
    code = str(details.get("code", "")).lower()
    error_type = str(details.get("type", "")).lower()
    markers = {code, error_type, str(details.get("status", "")).lower()}
    quota = bool(markers & {"insufficient_quota", "quota_exceeded", "billing_not_active",
                            "billing_hard_limit_reached", "payment_required"})
    try:
        retry_header = exc.headers.get("Retry-After")
    except AttributeError:
        retry_header = None
    if retry_header is None:
        retry_after = None
    else:
        try:
            retry_after = float(retry_header)
            if retry_after < 0:
                retry_after = 3600.0
        except (ValueError, TypeError):
            retry_after = 3600.0
    if status == 401:
        kind = "authentication"
    elif status in (402, 403, 429) and (status == 402 or quota):
        kind = "quota"
    elif status == 403:
        kind = "access"
    elif status == 404:
        kind = "model_unavailable"
    elif status == 429:
        kind = "rate_limit"
    elif status in (408, 504):
        kind = "timeout"
    elif status in (500, 502, 503):
        kind = "temporary"
    else:
        kind = "provider"
    transient = ((kind in ("timeout", "temporary") and (retry_after is None or retry_after <= 2))
                 or (kind == "rate_limit" and retry_after is not None and retry_after <= 2))
    return ProviderRequestError(f"{provider} API returned HTTP {status}", status=status,
                                kind=kind, transient=transient, retry_after=retry_after)


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str],
               provider: str, *, timeout: float = 120,
               response_limit: int | None = None) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            body = res.read() if response_limit is None else res.read(response_limit + 1)
            if response_limit is not None and len(body) > response_limit:
                raise ProviderRequestError("AI response is too large", kind="bad_response")
            data = json.loads(body.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise _http_failure(exc, provider) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        kind = "timeout" if isinstance(reason, (TimeoutError, socket.timeout)) else "network"
        raise ProviderRequestError(f"{provider} API connection problem", kind=kind,
                                   transient=True) from None
    except (ValueError, UnicodeError) as exc:
        raise ProviderRequestError(f"{provider} API returned invalid response JSON",
                                   kind="bad_response") from None
    if not isinstance(data, dict):
        raise ProviderRequestError(f"{provider} API response was not an object",
                                   kind="bad_response")
    if data.get("error"):
        raise ProviderRequestError(f"{provider} API reported an error", kind="provider")
    return data


def _parse_netlist(raw: str, provider: str, *, clarify: bool = False) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        decoded = parse_json(text)
    except (ValueError, TypeError) as exc:
        raise CircuitError(f"{provider} did not return valid netlist JSON") from exc
    if decoded.get("status") in ("refused", "out_of_scope"):
        raise RequestDecisionError(decoded["status"])
    if clarify and set(decoded) == {"question"}:
        question = decoded["question"]
        if isinstance(question, str) and question.strip() and len(question) <= 300:
            raise ClarificationRequired(question.strip())
    if not isinstance(decoded.get("components"), list) or not isinstance(decoded.get("nets"), list):
        raise CircuitError(f"{provider} JSON must contain components and nets arrays")
    return decoded


def _gemini(full_text: str, model: str, key: str, *, timeout: float = 120,
            clarify: bool = False, edit: bool = False) -> str:
    payload = {
        "contents": [{"role": "user", "parts": [{"text": full_text}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseJsonSchema": {"anyOf": [
                SCHEMA,
                {"type": "object", "properties": {"status": {"type": "string", "enum": ["refused", "out_of_scope"]}}, "required": ["status"]},
                *([{"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}] if clarify else []),
            ]},
        },
    }
    if edit:
        del payload["generationConfig"]["responseJsonSchema"]
    safe_model = urllib.parse.quote(model, safe="-._/")
    data = _post_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{safe_model}:generateContent",
        payload, {"x-goog-api-key": key}, "gemini", timeout=timeout,
        **(_EDIT_RESPONSE_OPTIONS if edit else {}),
    )
    if data.get("promptFeedback", {}).get("blockReason"):
        raise RequestDecisionError("refused")
    try:
        if data["candidates"][0].get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST"):
            raise RequestDecisionError("refused")
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts)
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderRequestError("Gemini returned no usable text", kind="bad_response") from None


def _anthropic(full_text: str, model: str, key: str, *, timeout: float = 120,
               edit: bool = False) -> str:
    payload = {
        "model": model,
        "max_tokens": 8192,
        "temperature": 0,
        "system": ("Return only the requested JSON object. No markdown or commentary."
                   if edit else "Return only the requested JSON netlist. No markdown or commentary."),
        "messages": [{"role": "user", "content": full_text}],
    }
    data = _post_json(
        PROVIDERS["anthropic"]["url"], payload,
        {"x-api-key": key, "anthropic-version": "2023-06-01"}, "anthropic", timeout=timeout,
        **(_EDIT_RESPONSE_OPTIONS if edit else {}),
    )
    if data.get("stop_reason") == "max_tokens":
        raise ProviderRequestError("Anthropic response was truncated; try a simpler circuit",
                                   kind="bad_response")
    blocks = data.get("content", [])
    if any(block.get("type") == "refusal" for block in blocks):
        raise RequestDecisionError("refused")
    raw = "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
    if not raw.strip():
        raise ProviderRequestError("Anthropic returned no text", kind="bad_response")
    return raw


def _openai_compatible(full_text: str, provider: str, model: str, key: str, *,
                       timeout: float = 120, edit: bool = False) -> str:
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Return only one valid JSON object. No markdown."},
            {"role": "user", "content": full_text},
        ],
    }
    data = _post_json(
        PROVIDERS[provider]["url"], payload,
        {"Authorization": f"Bearer {key}"}, provider, timeout=timeout,
        **(_EDIT_RESPONSE_OPTIONS if edit else {}),
    )
    try:
        choice = data["choices"][0]
        if choice.get("finish_reason") == "content_filter" or choice.get("message", {}).get("refusal"):
            raise RequestDecisionError("refused")
        if choice.get("finish_reason") == "length":
            raise ProviderRequestError(f"{provider} response was truncated", kind="bad_response")
        content = choice["message"]["content"]
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(part.get("text", "") for part in content if isinstance(part, dict))
        raise TypeError("No text content")
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderRequestError(f"{provider} returned no usable text", kind="bad_response") from None


_EDIT_RESPONSE_OPTIONS = {"response_limit": 1024 * 1024}


def _provider_credentials(provider: str | None, model: str | None,
                          api_key: str | None) -> tuple[str, str, str]:
    if not isinstance(provider, str) or not provider.strip():
        raise CircuitError("Choose an AI provider")
    provider = ALIASES.get(provider.strip().lower(), provider.strip().lower())
    if provider not in PROVIDERS:
        raise CircuitError(
            f"Unsupported AI provider: {provider}. Available: {', '.join(list_providers())}"
        )
    if not isinstance(model, str) or not model.strip():
        raise CircuitError("Choose a model ID")
    key_name = PROVIDERS[provider]["key"]
    key, _ = resolve_api_key(key_name, api_key)
    if not key:
        raise CircuitError(f"{key_name} is not set")
    return provider, model.strip(), key


def generate_netlist(
    user_prompt: str,
    provider: str | None = None,
    model: str | None = None,
    correction: str = "",
    api_key: str | None = None,
    *,
    timeout: float = 120,
    retry_transient: bool = False,
    clarify: bool = False,
    on_model: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Generate and validate a JSON netlist using the selected AI provider."""
    decision = decide_request(user_prompt)
    if decision.status in ("refused", "out_of_scope"):
        raise RequestDecisionError(decision.status)
    if decision.status == "needs_clarification":
        raise ClarificationRequired(decision.question, decision.assumption)
    if not 0 < timeout <= 600:
        raise ValueError("Request timeout must be greater than 0 and at most 600 seconds")
    provider, chosen_model, key = _provider_credentials(provider, model, api_key)

    full_text = PROMPT + user_prompt
    full_text += ('\nIf the request is unrelated to circuits, return only {"status":"out_of_scope"}.'
                  ' If its purpose is clearly harmful, return only {"status":"refused"}.')
    if clarify:
        full_text += (
            '\nIf essential wiring is ambiguous, return only {"question":"one short question"}.'
            " Ask only when you cannot determine the intended connections."
        )
    def request(model_id: str, request_text: str) -> str:
        options = {"timeout": timeout} if timeout != 120 else {}
        if provider == "gemini":
            if clarify:
                options["clarify"] = True
            return _gemini(request_text, model_id, key, **options)
        if provider == "anthropic":
            return _anthropic(request_text, model_id, key, **options)
        return _openai_compatible(request_text, provider, model_id, key, **options)

    repair_feedback = correction.strip()
    last_netlist = None
    explicit_values: dict[str, tuple[str, str]] = {}
    for repair_attempt in range(MAX_NETLIST_REPAIR_ATTEMPTS + 1):
        request_text = full_text
        if repair_feedback:
            request_text += (
                "\n\nPREVIOUS OUTPUT WAS REJECTED. Return a corrected full netlist and "
                "preserve all intended components and connections. Preserve every value "
                "explicitly stated in the original request; change only inferred values. "
                "Do not claim unsupported "
                "circuit is possible. Exact validation error: " + repair_feedback[:1200]
            )
        try:
            try:
                raw = request(chosen_model, request_text)
            except ProviderRequestError as exc:
                if retry_transient and exc.transient and (exc.retry_after is None or exc.retry_after <= 2):
                    time.sleep(exc.retry_after if exc.retry_after is not None else 0.25)
                    raw = request(chosen_model, request_text)
                else:
                    raise
            netlist = normalize_netlist_values(_parse_netlist(raw, provider, clarify=clarify))
            if last_netlist is None:
                explicit_values = explicit_component_values(user_prompt, netlist)
            else:
                preserve_explicit_values(netlist, explicit_values)
            generated_terms = " ".join(
                str(component.get(field, ""))
                for component in netlist["components"] if isinstance(component, dict)
                for field in ("id", "type", "value")
            )
            if generated_terms.strip() and decide_request(generated_terms.replace("_", " ")).status == "refused":
                raise RequestDecisionError("refused")
            last_netlist = netlist
            validated_model = validate_model(netlist)
            design_mismatches = check_design_targets(user_prompt, validated_model)
            if design_mismatches and repair_attempt >= MAX_NETLIST_REPAIR_ATTEMPTS:
                corrected = apply_design_corrections(netlist, design_mismatches, explicit_values)
                if corrected is not None:
                    corrected_model = validate_model(corrected)
                    if not check_design_targets(user_prompt, corrected_model):
                        netlist = corrected
                        last_netlist = netlist
                        validated_model = corrected_model
                        design_mismatches = ()
            if design_mismatches:
                fixed_values = [item for item in design_mismatches
                                if item.explicit_conflict]
                if fixed_values:
                    raise NetlistGenerationError(
                        "The requested electrical target conflicts with explicitly requested "
                        "component values; those values were kept unchanged. "
                        + " ".join(item.message for item in fixed_values), netlist,
                    )
                raise CircuitError(" ".join(item.message for item in design_mismatches))
        except (ClarificationRequired, RequestDecisionError, ProviderRequestError,
                NetlistGenerationError):
            raise
        except CircuitError as exc:
            if repair_attempt >= MAX_NETLIST_REPAIR_ATTEMPTS:
                message = (f"{provider} returned an invalid netlist after "
                           f"{MAX_NETLIST_REPAIR_ATTEMPTS} correction attempts: {exc}")
                if last_netlist is not None:
                    raise NetlistGenerationError(message, last_netlist) from exc
                raise CircuitError(message) from exc
            repair_feedback = str(exc)
            continue
        if on_model is not None:
            on_model(chosen_model)
        return netlist
    raise AssertionError("unreachable")
