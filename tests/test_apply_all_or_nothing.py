"""`existing apply` writes the whole spec or nothing. It edited the board file
step by step: a late failure left the earlier steps in it and said nothing was
written."""

import shutil

import pytest
from conftest import BOARDS

from boardwright import existing
from boardwright.cli import main
from boardwright.model import Board

NAME = "stm32f103_4l"
ART = """
	(footprint "Logos:Art"
		(layer "F.Cu")
		(uuid "11111111-2222-3333-4444-555555555555")
		(at 120 120)
		(property "Reference" "G1"
			(at 0 0 0)
			(layer "F.SilkS")
			(uuid "11111111-2222-3333-4444-555555555556")
		)
	)"""


@pytest.fixture
def stm(tmp_path):
    dst = tmp_path / NAME
    shutil.copytree(BOARDS / NAME, dst, ignore=shutil.ignore_patterns("out", "boardwright_out", "board.py", "__pycache__"))
    return dst


def _pcb(d):
    return d / f"{NAME}.kicad_pcb"


def _apply(d, spec, *flags):
    (d / "boardwright_spec.py").write_text(spec)
    return main(["existing", str(d), "apply", *flags])


@pytest.mark.parametrize("route, code, says", [
    ('("U1.10", "J2.1")', 64, "U1.10 is on PA0 and J2.1 on +3V3"),
    ('("U1.10", "J99.1")', 64, "no pad J99.1"),
    ('("U1.10", "J2.6", {"width": 6.0})', 1, "could not route"),
], ids=["two nets", "no such pad", "no way through"])
def test_a_route_that_fails_leaves_the_ripped_up_net_in_place(stm, capsys, route, code, says):
    pads = [f"{p.ref}.{p.num}" for p in Board(_pcb(stm)).pads if p.net == "PA0"]
    route = route.replace("J2.6", next(p for p in pads if p != "U1.10"))
    before = _pcb(stm).read_bytes()
    assert _apply(stm, f'RIPUP = ["PA0"]\nROUTES = [{route}]\n') == code
    err = capsys.readouterr().err
    assert says in err and "nothing written" in err
    assert _pcb(stm).read_bytes() == before


def test_a_refused_move_leaves_a_removed_footprint_in_place(stm, capsys):
    t = _pcb(stm).read_text()
    i = t.index("\n\t(footprint ")
    _pcb(stm).write_text(t[:i] + ART + t[i:])
    before = _pcb(stm).read_bytes()
    assert _apply(stm, 'REMOVE = ["G1"]\nMOVE = {"C1": (12, 33, 0)}\n') == 1
    assert "nothing written" in capsys.readouterr().out
    assert _pcb(stm).read_bytes() == before


def test_a_board_saved_by_someone_else_meanwhile_is_not_overwritten(stm, monkeypatch, capsys):
    real = existing.dedupe

    def saved_meanwhile(text):
        _pcb(stm).write_text(_pcb(stm).read_text() + "\n")
        return real(text)
    monkeypatch.setattr(existing, "dedupe", saved_meanwhile)
    before = _pcb(stm).read_text()
    assert _apply(stm, 'VIAS = [("GND", 5.0, 5.0)]\n') == 1
    assert "changed on disk since it was read" in capsys.readouterr().err
    assert _pcb(stm).read_text() == before + "\n"
