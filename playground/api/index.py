"""HTTP API for the CircuitGen browser playground.

This module intentionally has no AI/provider calls and never writes user files.
"""
from __future__ import annotations

import json
import logging
import re
import sys
import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

import circuitgen
from circuitgen import __version__
from circuitgen.api import NetlistRenderError, from_netlist, validate
from circuitgen.export import OUTPUT_FORMATS, SchematicStyle
from circuitgen.colors import normalize_color
from circuitgen.symbols import BUILTIN_SYMBOLS

MAX_REQUEST_BYTES = 64 * 1024
MAX_COMPONENTS = 24
MAX_NETS = 30
MAX_DECLARED_PINS = 512
MAX_PIN_REFERENCES = 512
MAX_JSON_DEPTH = 16
MAX_RENDER_RESPONSE_BYTES = 3 * 1024 * 1024
MAX_EXPORT_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_DIAGNOSTIC_LENGTH = 300
_LOGGER = logging.getLogger(__name__)

_DEFAULT_SETTINGS: dict[str, Any] = {
    "color": "#000000",
    "background": "transparent",
    "component_color": None,
    "wire_color": None,
    "text_color": None,
    "show_component_ids": True,
    "show_component_values": True,
    "optimize": False,
}
_SETTING_KEYS = frozenset(_DEFAULT_SETTINGS)
_PATH_PATTERN = re.compile(r"(?i)(?:[a-z]:\\(?:[^\s<>\"|?*]+\\?)+|/(?:[^\s<>\"']+/)+[^\s<>\"']*)")
_CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


class PlaygroundError(Exception):
    """An expected request failure with a stable public response."""

    def __init__(self, status: int, code: str, message: str,
                 diagnostics: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.diagnostics = diagnostics or []


def _error_body(code: str, message: str,
                diagnostics: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if diagnostics:
        error["diagnostics"] = diagnostics
    return {"error": error}


def _safe_diagnostic(message: str) -> str:
    """Keep useful engine text while removing controls and local paths."""
    safe = _CONTROL_PATTERN.sub(" ", str(message))
    safe = _PATH_PATTERN.sub("[local path]", safe)
    safe = " ".join(safe.split())
    return safe[:MAX_DIAGNOSTIC_LENGTH]


def _error_response(error: PlaygroundError) -> JSONResponse:
    return JSONResponse(
        _error_body(error.code, error.message, error.diagnostics),
        status_code=error.status,
    )


def _reject_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant: {value}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        if isinstance(value, str):
            value.encode("utf-8")
        result[key] = value
    return result


def _check_json_depth(body: bytes) -> None:
    depth = 0
    in_string = False
    escaped = False
    for byte in body:
        if in_string:
            if escaped:
                escaped = False
            elif byte == ord("\\"):
                escaped = True
            elif byte == ord('"'):
                in_string = False
            continue
        if byte == ord('"'):
            in_string = True
        elif byte in (ord("{"), ord("[")):
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise PlaygroundError(400, "json_too_deep", "JSON nesting exceeds the service limit.")
        elif byte in (ord("}"), ord("]")):
            depth = max(0, depth - 1)


async def _read_json(request: Request) -> Any:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise PlaygroundError(415, "unsupported_media_type", "Send the request as application/json.")

    content_length = request.headers.get("content-length")
    if content_length is not None:
        if not content_length.isdecimal():
            raise PlaygroundError(400, "invalid_content_length", "Content-Length must be a valid byte count.")
        if len(content_length) > 20:
            raise PlaygroundError(413, "request_too_large", "Request body exceeds the 64 KiB service limit.")
        if int(content_length) > MAX_REQUEST_BYTES:
            raise PlaygroundError(413, "request_too_large", "Request body exceeds the 64 KiB service limit.")

    chunks = bytearray()
    async for chunk in request.stream():
        if len(chunks) + len(chunk) > MAX_REQUEST_BYTES:
            raise PlaygroundError(413, "request_too_large", "Request body exceeds the 64 KiB service limit.")
        chunks.extend(chunk)

    raw = bytes(chunks)
    _check_json_depth(raw)
    try:
        return json.loads(raw.decode("utf-8"), parse_constant=_reject_constant, object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        diagnostic = {
            "message": f"Invalid JSON at line {exc.lineno}, column {exc.colno}.",
            "line": exc.lineno,
            "column": exc.colno,
        }
        raise PlaygroundError(400, "invalid_json", "Request body is not valid JSON.", [diagnostic]) from None
    except (UnicodeDecodeError, RecursionError, ValueError):
        raise PlaygroundError(400, "invalid_json", "Request body is not valid JSON.") from None


def _validate_request_fields(payload: Any, *, exporting: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    if not isinstance(payload, dict):
        raise PlaygroundError(422, "invalid_request", "Request body must be a JSON object.")
    allowed = {"netlist", "settings"}
    if exporting:
        allowed.add("format")
        if payload.get("format") == "spice":
            allowed.add("spice")
    if set(payload) - allowed:
        raise PlaygroundError(422, "invalid_request", "Request contains unsupported fields.")
    if "netlist" not in payload:
        raise PlaygroundError(422, "invalid_request", "Request must include a netlist object.")
    if exporting and "format" not in payload:
        raise PlaygroundError(422, "invalid_request", "Export request must include a format.")
    if exporting and payload["format"] in ("json", "kicad", "spice"):
        if payload.get("settings", {}) != {}:
            raise PlaygroundError(422, "invalid_settings", "Appearance applies only to SVG, PNG and PDF.")
        return payload["netlist"], {}
    return payload["netlist"], _validate_settings(payload.get("settings", {}))


def _validate_settings(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise PlaygroundError(422, "invalid_settings", "Settings must be a JSON object.")
    if set(raw) - _SETTING_KEYS:
        raise PlaygroundError(422, "invalid_settings", "Settings contain unsupported fields.")
    settings = {**_DEFAULT_SETTINGS, **raw}
    try:
        settings["color"] = normalize_color(settings["color"])
    except (TypeError, ValueError):
        raise PlaygroundError(422, "invalid_settings", "Base color must be a six-digit hex color.") from None
    for key in ("show_component_ids", "show_component_values", "optimize"):
        if type(settings[key]) is not bool:
            raise PlaygroundError(422, "invalid_settings", f"{key} must be true or false.")
    try:
        style = SchematicStyle(
            background=settings["background"],
            component_color=settings["component_color"],
            wire_color=settings["wire_color"],
            text_color=settings["text_color"],
            show_component_ids=settings["show_component_ids"],
            show_component_values=settings["show_component_values"],
        )
    except (TypeError, ValueError):
        raise PlaygroundError(422, "invalid_settings", "Appearance settings contain an unsupported color or value.") from None
    settings["style"] = style
    return settings


def _check_netlist_limits(netlist: Any) -> None:
    if not isinstance(netlist, dict):
        raise PlaygroundError(422, "invalid_netlist", "Netlist must be a JSON object.")
    components = netlist.get("components")
    nets = netlist.get("nets")
    if isinstance(components, list) and len(components) > MAX_COMPONENTS:
        raise PlaygroundError(413, "component_limit_exceeded", "Netlist exceeds the 24 component service limit.")
    if isinstance(nets, list) and len(nets) > MAX_NETS:
        raise PlaygroundError(413, "net_limit_exceeded", "Netlist exceeds the 30 net service limit.")

    declared_pins = 0
    if isinstance(components, list):
        for component in components:
            if not isinstance(component, dict):
                continue
            if "pins" in component:
                pins = component["pins"]
                if isinstance(pins, list):
                    declared_pins += len(pins)
            else:
                kind = component.get("type")
                symbol = BUILTIN_SYMBOLS.get(kind) if isinstance(kind, str) else None
                if symbol is not None:
                    declared_pins += len(symbol.pin_names)
            if declared_pins > MAX_DECLARED_PINS:
                raise PlaygroundError(413, "pin_limit_exceeded", "Netlist exceeds the 512 declared pin service limit.")

    if isinstance(nets, list):
        pin_references = sum(
            len(net["pins"])
            for net in nets
            if isinstance(net, dict) and isinstance(net.get("pins"), list)
        )
        if pin_references > MAX_PIN_REFERENCES:
            raise PlaygroundError(413, "pin_reference_limit_exceeded",
                                  "Netlist exceeds the 512 pin reference service limit.")


def _validate_netlist(netlist: Any) -> dict[str, Any]:
    _check_netlist_limits(netlist)
    result = validate(netlist)
    if not result.valid:
        diagnostics = [{"message": _safe_diagnostic(message)} for message in result.errors]
        raise PlaygroundError(422, "invalid_netlist", "Netlist failed structural validation.", diagnostics)
    return netlist


def _render(netlist: dict[str, Any], settings: dict[str, Any]):
    try:
        return from_netlist(
            netlist,
            output=None,
            optimize=settings["optimize"],
            color=settings["color"],
            style=settings["style"],
        )
    except NetlistRenderError as exc:
        message = _safe_diagnostic(str(exc))
        raise PlaygroundError(422, "render_failed", "CircuitGen could not render this netlist.",
                              ([{"message": message}] if message else [])) from None


def _security_headers(response: Response) -> Response:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


app = FastAPI(title="CircuitGen Playground API", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    return _security_headers(await call_next(request))


@app.exception_handler(PlaygroundError)
async def handle_playground_error(request: Request, exc: PlaygroundError):
    return _security_headers(_error_response(exc))


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(request: Request, exc: StarletteHTTPException):
    # Preserve framework status codes without returning its internal detail text.
    return _security_headers(JSONResponse(
        _error_body("http_error", "The requested API route or method is not available."),
        status_code=exc.status_code,
        headers=exc.headers,
    ))


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception):
    # Record only the exception type; never log its text or the request body.
    _LOGGER.error("Unhandled playground API error type=%s", type(exc).__name__)
    return _security_headers(JSONResponse(
        _error_body("internal_error", "The playground could not complete this request."),
        status_code=500,
    ))


@app.post("/api/render")
async def render_endpoint(request: Request):
    started = time.perf_counter()
    try:
        payload = await _read_json(request)
        netlist, settings = _validate_request_fields(payload, exporting=False)
        netlist = _validate_netlist(netlist)
        result = _render(netlist, settings)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response = JSONResponse({
            "svg": result.svg,
            "electrical": result.electrical_report.as_dict() if result.electrical_report else None,
            "engine_version": __version__,
            "netlist_exports": hasattr(circuitgen, "encode_netlist"),
            "bom_available": hasattr(circuitgen, "bom"),
            "duration_ms": elapsed_ms,
        })
        if len(response.body) > MAX_RENDER_RESPONSE_BYTES:
            raise PlaygroundError(422, "output_too_large", "Rendered SVG exceeds the 3 MiB service limit.")
        return _security_headers(response)
    except PlaygroundError as exc:
        return _error_response(exc)


@app.post("/api/bom")
async def bom_endpoint(request: Request):
    try:
        payload = await _read_json(request)
        if not isinstance(payload, dict) or "netlist" not in payload or set(payload) - {"netlist", "series"}:
            raise PlaygroundError(422, "invalid_request", "Supply a netlist and optional series.")
        series = payload.get("series")
        if series not in (None, "E6", "E12", "E24", "E96"):
            raise PlaygroundError(422, "invalid_option", "Choose E6, E12, E24, or E96.")
        if not hasattr(circuitgen, "bom"):
            raise PlaygroundError(503, "bom_unavailable", "This backend does not support BOM generation yet.")
        netlist = _validate_netlist(payload["netlist"])
        result = circuitgen.bom(netlist, series=series)
        return _security_headers(JSONResponse({
            "bom": json.loads(circuitgen.bom_json(result)),
            "csv": circuitgen.bom_csv(result),
        }))
    except PlaygroundError as exc:
        return _error_response(exc)
    except ValueError:
        return _error_response(PlaygroundError(422, "invalid_netlist", "Could not build a BOM from this netlist."))


def _spice_options(raw: Any):
    if not isinstance(raw, dict) or set(raw) - {"reference_net", "ac_phase_degrees"}:
        raise PlaygroundError(422, "invalid_option", "Use reference_net and ac_phase_degrees only.")
    reference = raw.get("reference_net")
    if reference is not None and (not isinstance(reference, str) or not reference.strip()):
        raise PlaygroundError(422, "invalid_reference", "Choose a net name for SPICE node 0.")
    phases = raw.get("ac_phase_degrees", {})
    if not isinstance(phases, dict) or len(phases) > MAX_COMPONENTS or any(
        type(value) not in (int, float) or not -sys.float_info.max <= value <= sys.float_info.max
        for value in phases.values()
    ):
        raise PlaygroundError(422, "invalid_option", "Supply a finite phase in degrees per AC source.")
    return circuitgen.SpiceOptions(reference_net=reference, ac_phase_degrees=phases)


def _netlist_export(netlist: dict, payload: dict) -> tuple[bytes, str, str, dict]:
    # The hosted 1.1.0 pin must keep serving image downloads until the release.
    if not hasattr(circuitgen, "encode_netlist"):
        raise PlaygroundError(503, "export_unavailable", "This backend needs CircuitGen 1.2.0 for netlist exports.")
    from circuitgen._exports import resolve_format

    target = resolve_format(payload["format"])
    spice = _spice_options(payload.get("spice", {})) if target.name == "spice" else None
    try:
        result = circuitgen.encode_netlist(netlist, output_format=target.name, spice=spice)
    except circuitgen.ExportError as exc:
        message = _safe_diagnostic(str(exc))
        if exc.diagnostic.code == "missing_field" and exc.diagnostic.field == "reference_net":
            message = "Choose a reference net for node 0 or connect a ground symbol."
        raise PlaygroundError(422, exc.diagnostic.code, message) from None
    data = result.content
    headers = {}
    if result.diagnostics:
        warnings = [_safe_diagnostic(item.message) for item in result.diagnostics[:3]]
        if len(result.diagnostics) > 3:
            warnings.append(f"{len(result.diagnostics) - 3} more warnings.")
        headers["X-CircuitGen-Warnings"] = json.dumps(warnings, ensure_ascii=True)
    return (data.encode("utf-8") if isinstance(data, str) else data,
            target.media_type, target.extension, headers)


@app.post("/api/export")
async def export_endpoint(request: Request):
    try:
        payload = await _read_json(request)
        netlist, settings = _validate_request_fields(payload, exporting=True)
        netlist = _validate_netlist(netlist)
        output_format = payload["format"]
        if output_format in ("json", "kicad", "spice"):
            data, media_type, extension, headers = _netlist_export(netlist, payload)
        elif output_format in OUTPUT_FORMATS:
            result = _render(netlist, settings)
            try:
                encoded = result.encode(output_format)
            except (RuntimeError, ValueError) as exc:
                message = _safe_diagnostic(str(exc))
                raise PlaygroundError(422, "export_failed", "CircuitGen could not export this schematic.",
                                      ([{"message": message}] if message else [])) from None
            data = encoded.encode("utf-8") if isinstance(encoded, str) else encoded
            media_type = {"svg": "image/svg+xml", "png": "image/png", "pdf": "application/pdf"}[output_format]
            extension = f".{output_format}"
            headers = {}
        else:
            raise PlaygroundError(422, "unsupported_format", "Choose svg, png, pdf, json, kicad or spice.")
        if len(data) > MAX_EXPORT_RESPONSE_BYTES:
            raise PlaygroundError(422, "output_too_large", "Export exceeds the 4 MiB service limit.")
        headers["Content-Disposition"] = f'attachment; filename="netlist{extension}"'
        if output_format == "svg":
            headers["Content-Security-Policy"] = "sandbox; default-src 'none'; style-src 'unsafe-inline'"
        return _security_headers(Response(content=data, media_type=media_type, headers=headers))
    except PlaygroundError as exc:
        return _error_response(exc)
