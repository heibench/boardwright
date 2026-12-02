"""Every `existing` verb and `review` key that takes a net name reads it as the
board stores it (V{slash}IN) or as KiCad's DRC report and XML netlist show it
(V/IN) (#233). Before, outside `reroute`, a shown name matched nothing: RIPUP
ripped up nothing, a TRACKS entry drew copper on a phantom net, and maxlen
passed a 13.65 mm net at 0 mm, each with exit 0."""

from types import SimpleNamespace

import pytest

from boardwright import existing
from boardwright.cli import main
from boardwright.review import review

PCB = "ldo_breakout.kicad_pcb"


@pytest.fixture
def slashed(ldo_copy):
    """The LDO example with VIN stored as V{slash}IN on the board."""
    f = ldo_copy / PCB
    t = f.read_text(encoding="utf-8")
    assert t.count('(net "VIN")') or t.count('"VIN"')
    f.write_text(t.replace('"VIN"', '"V{slash}IN"'), encoding="utf-8")
    return ldo_copy


def _spec(d, text):
    (d / "boardwright.py").write_text(text, encoding="utf-8")


def test_nets_lists_a_net_by_its_shown_name(slashed, capsys):
    assert existing.nets(slashed, "V/IN") == 0
    assert capsys.readouterr().out.startswith("V{slash}IN")


def test_ripup_takes_the_shown_name(slashed, capsys):
    _spec(slashed, 'RIPUP = ["V/IN"]\n')
    assert main(["existing", str(slashed), "apply"]) == 0
    out = capsys.readouterr().out
    n = int(out.split("ripped up ")[1].split()[0])
    assert n > 0, out
    assert '(net "V{slash}IN")' not in "".join(ln for ln in (slashed / PCB).read_text(encoding="utf-8").splitlines()
                                              if "(segment" in ln)


@pytest.mark.parametrize("spec", [
    'RIPUP = ["NOPE"]\n',
    'TRACKS = [("NOPE", [(1, 1), (2, 1)], 0.25, "F.Cu")]\n',
    'VIAS = [("NOPE", 1, 1)]\n',
])
def test_an_unknown_net_is_refused_and_nothing_written(slashed, capsys, spec):
    before = (slashed / PCB).read_bytes()
    _spec(slashed, spec)
    assert main(["existing", str(slashed), "apply"]) == 64
    assert "no net 'NOPE'" in capsys.readouterr().err
    assert (slashed / PCB).read_bytes() == before


def test_a_track_on_the_shown_name_goes_on_the_stored_net(slashed):
    _spec(slashed, 'TRACKS = [("V/IN", [(1, 1), (2, 1)], 0.25, "F.Cu")]\n')
    assert main(["existing", str(slashed), "apply"]) == 0
    t = (slashed / PCB).read_text(encoding="utf-8")
    assert '"V/IN"' not in t


def _review(d, keys):
    return review(d / PCB, SimpleNamespace(REVIEW=keys))


def test_maxlen_and_skew_judge_the_shown_name_and_fail_an_unknown_one(slashed):
    fails = _review(slashed, {"maxlen": {"V/IN": 1.0}})
    assert any(f.startswith("net V/IN is ") for f in fails), fails       # 0.00 mm, a pass, before
    assert _review(slashed, {"maxlen": {"NOPE": 1.0}}) == ["maxlen NOPE: no such net"]
    fails = _review(slashed, {"skew": [("V/IN", "GND", 0.0)]})
    assert any(f.startswith("V/IN/GND length mismatch") for f in fails), fails
    assert _review(slashed, {"skew": [("V/IN", "NOPE", 1.0)]}) == ["skew V/IN/NOPE: no such net NOPE"]


def test_apart_and_expanded_keys_find_the_shown_name(slashed):
    fails = _review(slashed, {"apart": [("V/IN", ["GND"], 0.01)]})
    assert not any("cannot judge" in f for f in fails), fails
    fails = _review(slashed, {"margin": [("V/IN", 5.0)]})
    assert any("V{slash}IN" in f for f in fails), fails                   # judged: within 5 mm of another net


def test_a_pattern_matches_the_shown_form(slashed, capsys):
    from boardwright.model import Board
    from boardwright.review import _expand
    assert existing.nets(slashed, "V/*") == 0
    assert capsys.readouterr().out.startswith("V{slash}IN")
    assert _expand(Board(slashed / PCB), ["V/*"]) == ["V{slash}IN"]


def test_ground_names_take_the_shown_form(slashed):
    from boardwright.model import Board
    from boardwright.review import _ground
    assert _ground(Board(slashed / PCB), {"ground": ["V/IN", "GND"]}) == ["V{slash}IN", "GND"]
