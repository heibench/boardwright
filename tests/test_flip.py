"""board.flip() turns a front footprint onto the back. KiCad writes some
footprint properties with no place or text effects, such as
`(property ki_fp_filters "C_*")`; flip() raised AttributeError on them."""

import re

import pytest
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
    out = flip(with_bare, 2)
    assert BARE in out
    assert out.replace(BARE, "", 1) == flip(fp, 2)


def test_a_placed_property_with_no_effects_is_moved_and_mirrored():
    """A property can carry a place and a layer but no text effects (pkidl
    writes them); _mirror_text raised IndexError on it. On the back it is
    mirrored, as KiCad mirrors every back-side text, shown or hidden."""
    fp = _front_footprint()
    i = fp.index("\n\t\t(pad ")
    out = flip(fp[:i] + '\n\t\t(property "Note" "x" (at 1 2 30) (layer "F.Fab") (hide yes))' + fp[i:], 2)
    r = float(re.search(r"\n\t\t\(at [-\d.]+ [-\d.]+(?: ([-\d.]+))?\)", fp).group(1) or 0)
    angle = copper.num(round((180 + 2 * r - 30) % 360, 6) % 360)
    assert angle != "30"
    assert (f'\n\t\t(property "Note" "x" (at 1 -2 {angle}) (layer "B.Fab") (hide yes) (effects (justify mirror)))'
            in out), out


# A footprint text on inner copper, front and back, as pcbnew 10.0 writes it in
# kicad-tools' tests/fixtures/footprint_promote/pcbnew_text_boxes_and_inner_flip.kicad_pcb
# (Copyright (c) 2AMLogic, MIT licence): the footprint "Acme:InnerPair" on a
# four-layer board, unturned, on the front and flipped onto the back (#287).
INNER_FRONT = '\n\t\t(fp_text user "INNER"\n\t\t\t(at 0 5 0)\n\t\t\t(layer "In1.Cu")\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)'
INNER_BACK = '\n\t\t(fp_text user "INNER"\n\t\t\t(at 0 -5 180)\n\t\t\t(layer "In2.Cu")\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify mirror)\n\t\t\t)\n\t\t)'


def _unturned_with(item: str) -> str:
    fp = re.sub(r"(\n\t\t\(at [-\d.]+ [-\d.]+)(?: [-\d.]+)?\)", r"\1)", _front_footprint(), count=1)
    i = fp.index("\n\t\t(pad ")
    return fp[:i] + item + fp[i:]


def test_inner_copper_mirrors_through_the_stack_as_pcbnew_flips_it():
    assert INNER_BACK in flip(_unturned_with(INNER_FRONT), 4)


def test_inner_layers_on_six_layers_and_two():
    from boardwright.update import _flip_layers

    six = '"In1.Cu" "In2.Cu" "In3.Cu" "In4.Cu" "F.Cu" "B.SilkS"'
    assert _flip_layers(six, 6) == '"In4.Cu" "In3.Cu" "In2.Cu" "In1.Cu" "B.Cu" "F.SilkS"'
    assert _flip_layers('"F.Cu" "*.Cu" "*.Mask"', 2) == '"B.Cu" "*.Cu" "*.Mask"'


def test_a_back_footprints_inner_pad_layers_match_its_library():
    """The library pad check reads a back-side pad's inner layers as KiCad
    flipped them: In2.Cu on the back of a four-layer board is In1.Cu in the library."""
    from boardwright import update

    pad = ('\n\t(pad "1" smd rect\n\t\t(at 0 1)\n\t\t(size 1 1)\n\t\t(layers {})\n\t)')
    mod = '(footprint "Lib:Inner"' + pad.format('"F.Cu" "In1.Cu"') + "\n)"
    fp = ('\n\t(footprint "Lib:Inner"\n\t\t(layer "B.Cu")\n\t\t(at 10 10)'
          + pad.format('"B.Cu" "In2.Cu"').replace("\n\t", "\n\t\t").replace("(at 0 1)", "(at 0 -1)") + "\n\t)")
    assert update.pad_differences(fp, mod, 4) == []
    assert update.pad_differences(fp, mod, 2) == ["pad 1 layers: \"F.Cu\" \"In2.Cu\" on the board, \"F.Cu\" \"In1.Cu\" in the library"]


def test_a_library_drawing_on_inner_copper_lands_mirrored_on_a_back_footprint():
    from boardwright import update

    mod = '(footprint "Lib:Inner"' + INNER_FRONT.replace("\n\t\t", "\n\t") + "\n)"
    fp = '\n\t(footprint "Lib:Old"\n\t\t(layer "B.Cu")\n\t\t(at 10 10)\n\t)'
    assert '(layer "In2.Cu")' in update.swap(fp, "Lib:Inner", mod, "library", 4)


def test_a_library_zone_lands_on_the_mirrored_layers_of_a_back_footprint():
    """A zone's (layers ...) clause is turned over too: F.Cu and In1.Cu are B.Cu and In4.Cu on six layers."""
    from boardwright import update

    zone = ('\n\t(zone\n\t\t(net 0)\n\t\t(net_name "")\n\t\t(layers "F.Cu" "In1.Cu")\n\t\t(hatch edge 0.5)\n'
            '\t\t(keepout\n\t\t\t(tracks not_allowed)\n\t\t)\n\t\t(polygon\n\t\t\t(pts\n'
            '\t\t\t\t(xy -1 -1) (xy 1 -1) (xy 1 1) (xy -1 1)\n\t\t\t)\n\t\t)\n\t)')
    fp = '\n\t(footprint "Lib:Old"\n\t\t(layer "B.Cu")\n\t\t(at 10 10)\n\t)'
    out = update.swap(fp, "Lib:Zone", '(footprint "Lib:Zone"' + zone + "\n)", "library", 6)
    assert '(layers "B.Cu" "In4.Cu")' in out


def _with_inner_layers(t: str, n: int) -> str:
    """Board text `t` (two copper layers) with n - 2 inner ones, numbered as KiCad 10 numbers them."""
    s, e = copper.blocks(t, ("layers",))[0]
    inner = "".join(f'\n\t\t({2 + 2 * k} "In{k}.Cu" signal)' for k in range(1, n - 1))
    return t[:s] + re.sub(r'\n\t\t\(2 "B\.Cu"', inner + '\n\t\t(2 "B.Cu"', t[s:e], count=1) + t[e:]


@pytest.mark.parametrize("layers,back", [(4, "In2.Cu"), (6, "In4.Cu")])
def test_place_flips_with_the_boards_own_layer_count(tmp_path, layers, back):
    """`place` counts the board's copper layers: a back part's In1.Cu text
    lands on In2.Cu on four layers and on In4.Cu on six."""
    from boardwright import board
    from boardwright.ses import copper_layers
    from boardwright.update import _footprints, _prop

    t = _with_inner_layers((BOARDS / "ldo_breakout" / "ldo_breakout.kicad_pcb").read_text(encoding="utf-8"), layers)
    assert len(copper_layers(t)) == layers
    spans = {_prop(t[a:b], "Reference"): (a, b) for a, b in _footprints(t)}
    ref = next(r for r, (a, b) in spans.items() if '\n\t\t(layer "F.Cu")' in t[a:b] and "(pad " in t[a:b])
    a, b = spans[ref]
    fp = t[a:b]
    i = fp.index("\n\t\t(pad ")
    t = t[:a] + fp[:i] + INNER_FRONT + fp[i:] + t[b:]
    pcb = tmp_path / "inner.kicad_pcb"
    pcb.write_text(t, encoding="utf-8")
    board.place(pcb, {r: (10, 10, 0, "B") if r == ref else (20, 20, 0) for r in spans})
    out = pcb.read_text(encoding="utf-8")
    placed = next(out[a:b] for a, b in _footprints(out) if _prop(out[a:b], "Reference") == ref)
    assert f'(layer "{back}")' in placed and '(layer "In1.Cu")' not in placed


def test_a_layer_name_in_a_librarys_text_is_left_as_written():
    """Only layer clauses are turned over: a back part's text that reads "In1.Cu" or "F.Cu" keeps its words."""
    from boardwright import update

    mod = '(footprint "Lib:Words"' + INNER_FRONT.replace("\n\t\t", "\n\t").replace(
        'user "INNER"', 'user "In1.Cu"').replace('(layer "In1.Cu")', '(layer "F.SilkS")') + "\n)"
    mod = mod.replace("\n)", INNER_FRONT.replace("\n\t\t", "\n\t").replace(
        'user "INNER"', 'user "F.Cu"').replace('(layer "In1.Cu")', '(layer "F.Fab")') + "\n)")
    fp = '\n\t(footprint "Lib:Old"\n\t\t(layer "B.Cu")\n\t\t(at 10 10)\n\t)'
    out = update.swap(fp, "Lib:Words", mod, "library", 4)
    assert 'fp_text user "In1.Cu"' in out and '(layer "B.SilkS")' in out
    assert 'fp_text user "F.Cu"' in out and '(layer "B.Fab")' in out


# Footprint text boxes as pcbnew 10.0 writes them, from the same kicad-tools
# fixture (MIT): J1's box on the front and on J2, flipped; and U1's angled boxes,
# whose angles on U3 (U1 flipped) are 90 and 150 (#289).
BOX_FRONT = ('\n\t\t(fp_text_box "ORD"\n\t\t\t(start -4 -2.5)\n\t\t\t(end 4 2.5)\n\t\t\t(margins 1.0025 1.0025 1.0025 1.0025)'
             '\n\t\t\t(layer "F.SilkS")\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left)'
             '\n\t\t\t)\n\t\t\t(border yes)\n\t\t)')
BOX_BACK = ('\n\t\t(fp_text_box "ORD"\n\t\t\t(start -4 2.5)\n\t\t\t(end 4 -2.5)\n\t\t\t(margins 1.0025 1.0025 1.0025 1.0025)'
            '\n\t\t\t(angle 180)\n\t\t\t(layer "B.SilkS")\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)'
            '\n\t\t\t\t(justify left mirror)\n\t\t\t)\n\t\t\t(border yes)\n\t\t)')


def test_a_text_box_is_turned_over_as_pcbnew_flips_it():
    assert BOX_BACK in flip(_unturned_with(BOX_FRONT), 2)


@pytest.mark.parametrize("front,back", [("90", "90"), ("30", "150"), ("150", "30"), ("-180", None)])
def test_a_text_boxs_angle_becomes_180_less_it(front, back):
    box = BOX_FRONT.replace("\n\t\t\t(layer", f"\n\t\t\t(angle {front})\n\t\t\t(layer")
    out = flip(_unturned_with(box), 2)
    if back is None:                            # pcbnew writes -180 as well as 180 (U3): either flips to 0
        assert re.search(r'\(margins [^)]*\)\s*\(layer "B\.SilkS"\)', out)
    else:
        assert re.search(rf'\(fp_text_box "ORD"[^"]*\(angle {back}\)\s*\(layer "B\.SilkS"\)', out)


def test_a_text_box_at_180_flips_to_no_angle():
    out = flip(_unturned_with(BOX_BACK.replace('"B.SilkS"', '"F.SilkS"').replace(" mirror", "")), 2)
    assert re.search(r'\(fp_text_box "ORD"\s*\(start -4 -2\.5\)\s*\(end 4 2\.5\)\s*\(margins [^)]*\)\s*\(layer "B\.SilkS"\)', out)


def test_a_library_text_box_is_turned_over_on_a_back_footprint():
    from boardwright import update

    mod = '(footprint "Lib:Box"' + BOX_FRONT.replace("\n\t\t", "\n\t") + "\n)"
    fp = '\n\t(footprint "Lib:Old"\n\t\t(layer "B.Cu")\n\t\t(at 10 10)\n\t)'
    out = update.swap(fp, "Lib:Box", mod, "library", 2)
    assert re.search(r'\(margins [^)]*\)\s*\(angle 180\)\s*\(layer "B\.SilkS"\)', out)
    front = update.swap(fp.replace('"B.Cu"', '"F.Cu"'), "Lib:Box", mod, "library", 2)
    assert "(angle" not in front


@pytest.mark.parametrize("text", ["TURN (angle 45)", "see (layer note)", r'say \"(angle 45)\" twice'])
def test_a_text_boxs_own_words_are_not_read_as_its_angle(text):
    """KiCad leaves parentheses in a box's text unescaped: the angle is the box's own token, after its text."""
    from boardwright import update

    box = BOX_FRONT.replace('"ORD"', f'"{text}"')
    assert f'(fp_text_box "{text}"' in flip(_unturned_with(box), 2)
    assert re.search(r'\(margins [^)]*\)\s*\(angle 180\)\s*\(layer "B\.SilkS"\)', flip(_unturned_with(box), 2))
    mod = '(footprint "Lib:Box"' + box.replace("\n\t\t", "\n\t") + "\n)"
    out = update.swap('\n\t(footprint "Lib:Old"\n\t\t(layer "B.Cu")\n\t\t(at 10 10)\n\t)', "Lib:Box", mod, "library", 2)
    assert f'(fp_text_box "{text}"' in out and re.search(r'\(margins [^)]*\)\s*\(angle 180\)', out)


def test_a_locked_text_box_is_turned_over():
    """KiCad 7 wrote a locked box as (fp_text_box locked "..."): its angle flips all the same."""
    box = BOX_FRONT.replace('(fp_text_box "ORD"', '(fp_text_box locked "TURN (angle 45)"')
    out = flip(_unturned_with(box), 2)
    assert '(fp_text_box locked "TURN (angle 45)"' in out
    assert re.search(r'\(margins [^)]*\)\s*\(angle 180\)\s*\(layer "B\.SilkS"\)', out)
