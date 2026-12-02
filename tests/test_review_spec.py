"""A REVIEW spec's keys and shapes are checked before anything is judged (#249).
A wrong shape was Python's error and "internal error", exit 2; a misspelt key
was ignored and the review passed; a bare name where a list was read was
taken letter by letter."""

import ast
from types import SimpleNamespace

import pytest

from boardwright import review as review_mod
from boardwright import review_spec
from boardwright.cli import main
from boardwright.errors import Usage
from boardwright.model import Board

PCB = "ldo_breakout.kicad_pcb"


def _bad(key):
    if key in review_spec._ROW:
        return [("x",)]                         # too short for every row, chain's three included
    if key in review_spec._DICT:
        return ["x"]
    return 5 if review_spec._VALUE[key] != review_spec.NUM else "x"


@pytest.mark.parametrize("key", review_spec.KEYS)
def test_every_key_refuses_a_wrong_shape_naming_the_key(key):
    with pytest.raises(Usage, match=rf"REVIEW {key}:"):
        review_spec.check({key: _bad(key)})


def test_an_unknown_key_is_refused_with_the_closest_one():
    with pytest.raises(Usage, match=r"unknown key 'segment'; did you mean 'segments'\?"):
        review_spec.check({"segment": [("*", 0)]})


def test_the_documented_example_is_accepted():
    """review.py's docstring REVIEW, every key's own example, passes the check."""
    doc = review_mod.__doc__
    tree = ast.parse(doc[doc.index("REVIEW = {"):doc.index("    }") + 5].strip())
    spec = ast.literal_eval(tree.body[0].value)
    review_spec.check(spec)
    assert len(spec) >= 20


@pytest.mark.parametrize("args", [["existing", "{d}", "review"], ["review", "{d}/" + PCB, "{d}/boardwright.py"]])
@pytest.mark.parametrize("text,said", [
    ('REVIEW = {"jogs": ["*"]}', "REVIEW jogs: entry '*' is not (NETS, mm)"),
    ('REVIEW = {"maxlen": ["VIN"]}', "REVIEW maxlen: ['VIN'] is not {NET: mm, ...}"),
    ('REVIEW = {"nokey": 1}', "unknown key 'nokey'"),
])
def test_a_bad_spec_exits_64_before_judging(ldo_copy, capsys, args, text, said):
    (ldo_copy / "boardwright.py").write_text(text + "\n", encoding="utf-8")
    assert main([a.format(d=ldo_copy) for a in args]) == 64
    cap = capsys.readouterr()
    assert said in cap.err, cap
    assert "internal error" not in cap.err


def test_a_bare_name_is_one_net_not_its_letters(ldo_copy):
    """`"ground": "GND"` was the nets G, N and D; tidy, via_in_pad and ref's
    nets read a bare name the same way."""
    from boardwright.tidy import tidy_check
    from boardwright.via_in_pad import via_in_pad_check
    b = Board(ldo_copy / PCB)
    assert review_mod._ground(b, {"ground": "GND"}) == ["GND"]
    assert tidy_check(b, {"tidy": "GND"}) == tidy_check(b, {"tidy": ["GND"]})
    assert via_in_pad_check(b, {"via_in_pad": "GND"}) == via_in_pad_check(b, {"via_in_pad": ["GND"]})
    one = review_mod.review(ldo_copy / PCB, SimpleNamespace(REVIEW={"ref": [("VIN", 0.0)]}))
    listed = review_mod.review(ldo_copy / PCB, SimpleNamespace(REVIEW={"ref": [(["VIN"], 0.0)]}))
    assert one == listed and any("VIN" in f for f in one), one


def test_a_build_refuses_a_bad_review_before_placing(ldo_copy, capsys, monkeypatch):
    """`place` and `verify` read REVIEW only after placing or routing."""
    monkeypatch.setenv("BOARDWRIGHT_KICAD_CLI", "/nonexistent/kicad-cli")
    f = ldo_copy / "board.py"
    f.write_text(f.read_text(encoding="utf-8") + '\nREVIEW = {"near": [("C1.1", "U1.3")]}\n', encoding="utf-8")
    before = sorted(p.name for p in ldo_copy.iterdir())
    assert main(["place", str(ldo_copy)]) == 64
    assert "REVIEW near: entry ('C1.1', 'U1.3') is not (PAD, PAD, mm)" in capsys.readouterr().err
    assert sorted(p.name for p in ldo_copy.iterdir()) == before
