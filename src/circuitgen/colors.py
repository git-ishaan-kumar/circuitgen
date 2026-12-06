"""Consistent, configurable schematic ink color."""
import re

_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")
_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")
_PAINT_PROPERTIES = frozenset(("fill", "stroke", "stop-color", "flood-color", "lighting-color"))
_START_TAG = re.compile(r"<[A-Za-z_][\w:.-]*(?:[^'\">]|\"[^\"]*\"|'[^']*')*>", re.DOTALL)
_ATTRIBUTE = re.compile(
    r"(?P<space>\s+)(?P<name>[A-Za-z_:][\w:.-]*)(?P<equals>\s*=\s*)"
    r"(?P<quote>['\"])(?P<value>.*?)(?P=quote)",
    re.DOTALL,
)
_STYLE_BLOCK = re.compile(r"(<style\b[^>]*>)(.*?)(</style\s*>)", re.IGNORECASE | re.DOTALL)
_CSS_DECLARATION = re.compile(
    r"(?P<before>(?:^|[;{])\s*)(?P<property>[\w-]+)(?P<colon>\s*:\s*)"
    r"(?P<value>#[0-9a-fA-F]{6})(?P<important>\s*!important)?(?P<after>\s*)"
    r"(?=[;}])",
    re.IGNORECASE | re.MULTILINE,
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
    """Recolor SVG paint values, leaving text and unrelated attributes unchanged."""
    if not isinstance(color, str) or not _COLOR.fullmatch(color):
        raise ValueError("color must be a six-digit hex string, e.g. '#000000'")

    def recolor_value(value: str) -> str:
        if _HEX_COLOR.fullmatch(value) and value.lower() != "#ffffff":
            return color
        return value

    def recolor_css(css: str) -> str:
        def replace_declaration(match: re.Match) -> str:
            prop = match.group("property").lower()
            value = match.group("value")
            if prop not in _PAINT_PROPERTIES or value.lower() == "#ffffff":
                return match.group(0)
            return (match.group("before") + match.group("property") + match.group("colon")
                    + color + (match.group("important") or "") + match.group("after"))

        return _CSS_DECLARATION.sub(replace_declaration, css)

    def recolor_tag(match: re.Match) -> str:
        tag = match.group(0)

        def replace_attribute(match: re.Match) -> str:
            name = match.group("name")
            value = match.group("value")
            if name.lower() == "style":
                value = recolor_css(value)
            elif name.lower() in _PAINT_PROPERTIES:
                value = recolor_value(value)
            return (match.group("space") + name + match.group("equals")
                    + match.group("quote") + value + match.group("quote"))

        return _ATTRIBUTE.sub(replace_attribute, tag)

    result = _START_TAG.sub(recolor_tag, svg)
    return _STYLE_BLOCK.sub(
        lambda match: match.group(1) + recolor_css(match.group(2)) + match.group(3),
        result,
    )
