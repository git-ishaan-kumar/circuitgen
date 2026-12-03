"""Consistent, configurable schematic ink color."""
import re

_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")
# Only paint declarations and attributes carry ink. A component value such as
# "#ff0000" must not be recoloured, and an eight-digit hex must not be
# half-substituted.
_PAINT = re.compile(
    r"(?P<prop>stroke|fill)(?P<sep>\s*[:=]\s*\"?)(?P<hex>#[0-9a-fA-F]{6})"
    r"(?![0-9a-fA-F])",
    re.IGNORECASE,
)


def normalize_color(color: str) -> str:
    """Validate and return a six-digit hex color, adding ``#`` if missing."""
    if not isinstance(color, str):
        raise ValueError("color must be a six-digit hex string, e.g. '#000000'")
    value = color.strip()
    if not value.startswith("#"):
        value = "#" + value
    if not _COLOR.fullmatch(value):
        raise ValueError("color must be a six-digit hex string, e.g. '#000000'")
    return value


def apply_ink_color(svg: str, color: str = "#000000") -> str:
    """Recolor schematic ink while preserving white symbol fills and label text."""
    if not isinstance(color, str) or not _COLOR.fullmatch(color):
        raise ValueError("color must be a six-digit hex string, e.g. '#000000'")

    def replace(match: re.Match) -> str:
        if match.group("hex").lower() == "#ffffff":
            return match.group(0)
        return (match.group("prop") + match.group("sep") + color)

    return _PAINT.sub(replace, svg)