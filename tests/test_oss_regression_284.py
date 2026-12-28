from boardwright.board import flip


def test_back_footprint_returns_to_front_with_readable_text():
    back = (
        '\n\t(footprint "Example:Resistor"'
        '\n\t\t(layer "B.Cu")'
        '\n\t\t(at 0 0)'
        '\n\t\t(property "Reference" "R1"'
        '\n\t\t\t(at 1 2 180)'
        '\n\t\t\t(layer "B.SilkS")'
        '\n\t\t\t(effects'
        '\n\t\t\t\t(font (size 1 1))'
        '\n\t\t\t\t(justify left mirror)'
        '\n\t\t\t)'
        '\n\t\t)'
        '\n\t)'
    )
    front = flip(back, 2)
    assert '\n\t\t(layer "F.Cu")' in front
    assert '(layer "F.SilkS")' in front
    assert "(justify left)" in front
    assert "mirror" not in front
