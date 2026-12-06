from circuitgen.colors import apply_ink_color, normalize_color


def test_ink_color_changes_only_complete_svg_paint_values():
    svg = (
        '<svg><path stroke="#112233" fill="#ffffff" '
        'data-color="#112233" data-stroke="#112233" '
        'aria-label="fill:#112233"/><text fill="#112233">'
        'label #112233 stroke="#112233"</text>'
        '<g style="stroke: #112233; fill:#ffffff; --custom:#112233"/>'
        '<style><![CDATA[.wire{stroke:#112233;fill:none}'
        '.label{fill:#112233}.keep{stroke:#ffffff}'
        '.long{stroke:#11223388}]]></style></svg>'
    )

    recolored = apply_ink_color(svg, "#445566")

    assert 'stroke="#445566"' in recolored
    assert 'fill="#ffffff"' in recolored
    assert 'data-color="#112233"' in recolored
    assert 'data-stroke="#112233"' in recolored
    assert 'aria-label="fill:#112233"' in recolored
    assert 'label #112233 stroke="#112233"' in recolored
    assert 'style="stroke: #445566; fill:#ffffff; --custom:#112233"' in recolored
    assert ".wire{stroke:#445566;fill:none}" in recolored
    assert ".label{fill:#445566}" in recolored
    assert ".keep{stroke:#ffffff}" in recolored
    assert ".long{stroke:#11223388}" in recolored


def test_normalize_color_validates_and_adds_hash():
    assert normalize_color("A1B2C3") == "#A1B2C3"
