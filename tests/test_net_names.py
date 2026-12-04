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
    (d / "boardwright_spec.py").write_text(text, encoding="utf-8")


def test_nets_lists_a_net_by_its_shown_name(slashed, capsys):
    assert existing.nets(slashed, "V/IN") == 0
    assert capsys.readouterr().out.startswith("V{slash}IN")


def _segments_on(d, net):
    from boardwright import copper
    t = (d / PCB).read_text(encoding="utf-8")
    return sum(1 for s, e in copper.blocks(t, ("segment",)) if f'(net "{net}")' in t[s:e])


def test_ripup_takes_the_shown_name_and_stays_repeatable(slashed, capsys):
    """RIPUP V/IN rips V{slash}IN's tracks; a second apply, the net now bare,
    runs again rather than refusing."""
    assert _segments_on(slashed, "V{slash}IN") > 0
    _spec(slashed, 'RIPUP = ["V/IN"]\n')
    assert main(["existing", str(slashed), "apply"]) == 0
    out = capsys.readouterr().out
    assert int(out.split("ripped up ")[1].split()[0]) > 0, out
    assert _segments_on(slashed, "V{slash}IN") == 0
    assert main(["existing", str(slashed), "apply"]) == 0


@pytest.mark.parametrize("spec", [
    'TRACKS = [("NOPE", [(1, 1), (2, 1)], 0.25, "F.Cu")]\n',
    'VIAS = [("NOPE", 1, 1)]\n',
    'ZONES = [("NOPE", "B.Cu", [(20, 2), (24, 2), (24, 4), (20, 4)])]\n',
])
def test_an_unknown_net_is_refused_and_nothing_written(slashed, capsys, spec):
    before = (slashed / PCB).read_bytes()
    _spec(slashed, spec)
    assert main(["existing", str(slashed), "apply"]) == 64
    assert "no net 'NOPE'" in capsys.readouterr().err
    assert (slashed / PCB).read_bytes() == before


def test_a_track_on_the_shown_name_goes_on_the_stored_net(slashed):
    before = _segments_on(slashed, "V{slash}IN")
    _spec(slashed, 'TRACKS = [("V/IN", [(1, 1), (2, 1)], 0.25, "F.Cu")]\n')
    assert main(["existing", str(slashed), "apply"]) == 0
    assert _segments_on(slashed, "V{slash}IN") == before + 1
    assert '"V/IN"' not in (slashed / PCB).read_text(encoding="utf-8")


@pytest.mark.parametrize("entry", ["5", '{"net": "GND"}', '"GND"', "(5, 1, 1)"])
def test_a_malformed_via_is_still_a_usage_error(slashed, capsys, entry):
    """#107: named as such, exit 64, not an internal error from the name lookup."""
    _spec(slashed, f"VIAS = [{entry}]\n")
    assert main(["existing", str(slashed), "apply"]) == 64
    assert "is not (net, x, y" in capsys.readouterr().err


def test_a_declared_zone_on_the_shown_name_is_judged_as_its_net(slashed):
    """review read ZONES unmapped: a V/IN polygon filled as V{slash}IN in zero
    pieces passed, and V{slash}IN's own tracks were 'routed through' it."""
    _spec(slashed, 'ZONES = [("V/IN", "B.Cu", [(20, 2), (24, 2), (24, 4), (20, 4)])]\n')
    assert main(["existing", str(slashed), "apply"]) == 0
    from boardwright import existing as ex
    fails = review(slashed / PCB, ex.spec(slashed))
    assert any("must fill as one piece" in f for f in fails), fails
    _spec(slashed, 'ZONES = [("V/IN", "F.Cu", [(-50, -50), (250, -50), (250, 250), (-50, 250)])]\n')
    fails = review(slashed / PCB, ex.spec(slashed))
    assert not any("V{slash}IN is routed through" in f for f in fails), fails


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


@pytest.fixture
def slashed_ground(ldo_copy):
    """The LDO example with GND stored as G{slash}ND."""
    f = ldo_copy / PCB
    f.write_text(f.read_text(encoding="utf-8").replace('"GND"', '"G{slash}ND"'), encoding="utf-8")
    return ldo_copy


def test_coverage_and_ref_take_a_shown_ground(slashed_ground):
    """ground = ["G/ND"]: coverage judges the G{slash}ND pour, and ref finds it
    under VIN; unmapped, coverage judged no pour and ref found no reference."""
    fails = _review(slashed_ground, {"ground": ["G/ND"], "coverage": {"B.Cu": 1.0}})
    assert any(f.startswith("G{slash}ND pour on B.Cu covers") for f in fails), fails
    mapped = _review(slashed_ground, {"ground": ["G/ND"], "ref": [(["VIN"], 0.0)]})
    raw = _review(slashed_ground, {"ground": ["NOPE"], "ref": [(["VIN"], 0.0)]})
    assert mapped != raw, (mapped, raw)


def test_live_and_edits_take_the_shown_name(slashed):
    """`live apply` and `edits` read the same spec names; RIPUP V/IN was
    'no net' there."""
    from boardwright import edits
    from boardwright.model import Board
    ops = edits.from_spec(SimpleNamespace(RIPUP=["V/IN"]), Board(slashed / PCB))
    assert {"op": "remove_routing", "nets": ["V{slash}IN"]} in ops["ops"]


def test_edits_meets_one_net_named_both_ways(slashed):
    """A track on V/IN through a via on V{slash}IN is one net; `edits` called
    it a clash, exit 2 (#233 review)."""
    from boardwright import edits
    from boardwright.model import Board
    m = SimpleNamespace(TRACKS=[("V/IN", [(20, 1), (22, 1)], 0.25, "F.Cu")], VIAS=[("V{slash}IN", 21, 1)])
    ops = edits.from_spec(m, Board(slashed / PCB))["ops"]
    assert {o["net"] for o in ops} == {"V{slash}IN"}, ops


def test_edits_routes_ignore_the_ripped_net_by_its_shown_name(slashed, monkeypatch):
    from boardwright import edits, route
    from boardwright.model import Board
    seen = {}
    def expand(m, board, ignore, project=None):
        seen["ignore"] = ignore
        return [], []
    monkeypatch.setattr(route, "expand", expand)
    edits.from_spec(SimpleNamespace(RIPUP=["V/IN"]), Board(slashed / PCB))
    assert seen["ignore"] == {"V{slash}IN"}


def test_the_stored_name_note_prints_once(capsys):
    from boardwright import netname
    netname._noted.clear()
    known = {"/A/B", "/A{slash}B"}
    assert netname.stored("/A/B", known) == netname.stored("/A/B", known) == "/A/B"
    assert capsys.readouterr().err.count("shows the same way") == 1


def test_ripup_of_copper_only_net_runs_twice(ldo_copy, capsys):
    """A net with tracks and no pad: the first apply rips it up, and the second,
    with nothing of it left, still runs; it refused "no net" (#233 review)."""
    from boardwright import copper
    f = ldo_copy / PCB
    t = f.read_text(encoding="utf-8")
    s, e = next((s, e) for s, e in copper.blocks(t, ("segment",)) if '(net "LED_A")' in t[s:e])
    f.write_text(t[:s] + t[s:e].replace('(net "LED_A")', '(net "ORPHAN")') + t[e:], encoding="utf-8")
    _spec(ldo_copy, 'RIPUP = ["ORPHAN"]\n')
    assert main(["existing", str(ldo_copy), "apply"]) == 0
    assert "ripped up 1 " in capsys.readouterr().out
    assert main(["existing", str(ldo_copy), "apply"]) == 0
