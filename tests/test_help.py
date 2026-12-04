"""`boardwright CMD --help` prints CMD's usage and exits 64, as bare CMD does,
before anything runs: no board is read and no KiCad is looked for (#146)."""

import pytest

from boardwright import cli
from boardwright.cli import main


@pytest.mark.parametrize("cmd", sorted(cli._MODULES) + ["doctor"])
@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_prints_usage_without_running(cmd, flag, monkeypatch, capsys):
    monkeypatch.setenv("BOARDWRIGHT_KICAD_CLI", "/nonexistent/kicad-cli")
    assert main([cmd, flag]) == 64
    cap = capsys.readouterr()
    text = cap.out + cap.err
    assert text.strip() and "kicad-cli" not in text.split("\n")[0] and "No such file" not in text


@pytest.mark.parametrize("args", [
    ["existing", "{d}", "apply", "--help"],
    ["existing", "{d}", "reroute", "--help"],
    ["existing", "{d}", "update", "-h"],
    ["existing", "{d}", "--help"],
    ["live", "apply", "--help"],
    ["gen", "{d}", "--help"],
    ["doctor", "x", "--help"],
])
def test_help_after_a_step_prints_usage_without_running(args, ldo_copy, monkeypatch, capsys):
    """`existing DIR apply --help` ran apply; reroute looked for a net named
    --help; `gen DIR --help` built (#242)."""
    monkeypatch.setenv("BOARDWRIGHT_KICAD_CLI", "/nonexistent/kicad-cli")
    (ldo_copy / "boardwright_spec.py").write_text('TRACKS = [("GND", [(1, 1), (2, 1)], 0.25, "F.Cu")]\n', encoding="utf-8")
    tree = lambda: {p.relative_to(ldo_copy): p.read_bytes() for p in ldo_copy.rglob("*") if p.is_file()}
    before = tree()
    assert main([a.format(d=ldo_copy) for a in args]) == 64
    cap = capsys.readouterr()
    text = cap.out + cap.err
    assert f"boardwright {args[0]}" in text and "'--help'" not in text and "'-h'" not in text, text
    assert tree() == before
    assert not (ldo_copy / "boardwright_out").exists()
