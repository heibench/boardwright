"""board.flip() turns a front footprint onto the back. KiCad writes some
footprint properties with no place or text effects, such as
`(property ki_fp_filters "C_*")`; flip() raised AttributeError on them."""

import re

from conftest import BOARDS

from boardwright import copper
from boardwright.board import flip

BARE = '\n\t\t(property ki_fp_filters "C_*")'


def _front_footprint() -> str:
    t = (BOARDS / "ldo_breakout" / "ldo_breakout.kicad_pcb").read_text(encoding="utf-8")
    return next(t[s:e] for s, e in copper.blocks(t, ("footprint",))
                if t[s:s + 3] == "\n\t(" and '\n\t\t(layer "F.Cu")' in t[s:e] and "(pad " in t[s:e])


def test_a_property_with_no_place_is_carried_over_unchanged():
    fp = _front_footprint()
    i = fp.index("\n\t\t(pad ")
    with_bare = fp[:i] + BARE + fp[i:]
    out = flip(with_bare)
    assert BARE in out
    assert out.replace(BARE, "", 1) == flip(fp)


def test_a_placed_property_with_no_effects_is_moved_and_mirrored():
    """A property can carry a place and a layer but no text effects (pkidl
    writes them); _mirror_text raised IndexError on it. On the back it is
    mirrored, as KiCad mirrors every back-side text, shown or hidden."""
    fp = _front_footprint()
    i = fp.index("\n\t\t(pad ")
    out = flip(fp[:i] + '\n\t\t(property "Note" "x" (at 1 2 30) (layer "F.Fab") (hide yes))' + fp[i:])
    r = float(re.search(r"\n\t\t\(at [-\d.]+ [-\d.]+(?: ([-\d.]+))?\)", fp).group(1) or 0)
    angle = copper.num(round((180 + 2 * r - 30) % 360, 6) % 360)
    assert angle != "30"
    assert (f'\n\t\t(property "Note" "x" (at 1 -2 {angle}) (layer "B.Fab") (hide yes) (effects (justify mirror)))'
            in out), out
