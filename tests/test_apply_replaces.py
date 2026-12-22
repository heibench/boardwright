"""`existing apply` over a track or via that is there already in another size: the
one asked for takes its place. It was dropped as an exact duplicate, exit 0 (#315)."""

import re

import pytest

from boardwright.cli import main
from boardwright.model import Board

NAME = "ldo_breakout.kicad_pcb"


def _apply(d, spec):
    (d / "boardwright_spec.py").write_text(spec)
    return main(["existing", str(d), "apply"])


def _longest(pcb):
    return max((t for t in Board(pcb).tracks if t.net == "GND"), key=lambda t: t.length)


def _same(pcb, track):
    return [t.width for t in Board(pcb).tracks if t.layer == track.layer and {t.a, t.b} == {track.a, track.b}]


@pytest.mark.parametrize("flip", [False, True], ids=["same way round", "other way round"])
def test_a_wider_track_takes_the_place_of_the_one_under_it(ldo_copy, capsys, flip):
    pcb = ldo_copy / NAME
    t = _longest(pcb)
    n = len(Board(pcb).tracks)
    ends = [t.b, t.a] if flip else [t.a, t.b]
    spec = f'TRACKS = [("GND", {ends}, 0.4, "{t.layer}")]\n'
    assert t.width == 0.25 and _apply(ldo_copy, spec) == 0
    assert _same(pcb, t) == [0.4] and len(Board(pcb).tracks) == n
    assert "1 replaced" in capsys.readouterr().out
    once = pcb.read_bytes()
    assert _apply(ldo_copy, spec) == 0
    assert pcb.read_bytes() == once and "0 replaced" in capsys.readouterr().out


def test_a_larger_via_takes_the_place_of_the_one_under_it(ldo_copy):
    pcb = ldo_copy / NAME
    v = Board(pcb).vias[0]
    assert v.size < 0.8
    assert _apply(ldo_copy, f'VIAS = [("{v.net}", {v.x}, {v.y}, 0.8, 0.45)]\n') == 0
    assert [(w.size, w.drill) for w in Board(pcb).vias if (w.x, w.y) == (v.x, v.y)] == [(0.8, 0.45)]


def test_two_widths_the_board_already_had_are_left_alone(ldo_copy):
    """Only what the spec draws replaces anything."""
    pcb = ldo_copy / NAME
    t = _longest(pcb)
    text = pcb.read_text(encoding="utf-8")
    ox, oy = Board(pcb).origin
    block = next(m.group() for m in re.finditer(r"\n\t\(segment\n.*?\n\t\)", text, re.S)
                 if f"{t.a[0] + ox:g}" in m.group() and f"{t.b[0] + ox:g}" in m.group() and f"{t.b[1] + oy:g}" in m.group())
    i = text.index(block)
    pcb.write_text(text[:i] + block.replace("(width 0.25)", "(width 0.3)") + text[i:], encoding="utf-8")
    assert sorted(_same(pcb, t)) == [0.25, 0.3]
    assert _apply(ldo_copy, 'TEXT = [("hello", 5, 5)]\n') == 0
    assert sorted(_same(pcb, t)) == [0.25, 0.3]
