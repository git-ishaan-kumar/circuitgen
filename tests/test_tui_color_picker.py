import pytest

from circuitgen.tui.screens.color_picker import _swatch_ink


@pytest.mark.parametrize(
    ("color", "expected"),
    [
        ("#008BB4", "white"),  # A high green channel alone is not enough for dark text.
        ("#808080", "black"),
        ("#0000FF", "white"),
        ("#FFFFFF", "black"),
    ],
)
def test_swatch_ink_uses_all_rgb_channels(color, expected):
    assert _swatch_ink(color) == expected
