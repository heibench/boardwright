"""An existing board's spec is boardwright_spec.py (#238). Named
boardwright.py, as the package is, it was imported in place of boardwright by
Python started in the project: `python -m boardwright existing . review` ran
the spec and exited 0, a review that never happened."""

import subprocess
import sys

import pytest

from boardwright.cli import main


@pytest.mark.parametrize("new_too", [False, True])
def test_a_boardwright_py_is_refused_with_the_new_name(ldo_copy, capsys, new_too):
    """Refused even beside a boardwright_spec.py: it shadows the package all the same."""
    (ldo_copy / "boardwright.py").write_text('REVIEW = {"segments": [("*", 0)]}\n', encoding="utf-8")
    if new_too:
        (ldo_copy / "boardwright_spec.py").write_text("REVIEW = {}\n", encoding="utf-8")
    assert main(["existing", str(ldo_copy), "review"]) == 64
    err = capsys.readouterr().err
    assert "if it is boardwright's spec, rename it to boardwright_spec.py; if not, rename or move it" in err


def test_the_spec_is_read_from_boardwright_spec_py(ldo_copy, capsys):
    (ldo_copy / "boardwright_spec.py").write_text('REVIEW = {"nokey": 1}\n', encoding="utf-8")
    assert main(["existing", str(ldo_copy), "review"]) == 64            # read, and its unknown key refused
    assert "unknown key 'nokey'" in capsys.readouterr().err


def test_python_m_boardwright_beside_the_spec_runs_the_tool(ldo_copy):
    """The spec's name doesn't shadow the package; a boardwright.py there would."""
    (ldo_copy / "boardwright_spec.py").write_text("REVIEW = {}\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "boardwright", "--version"], cwd=ldo_copy, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("boardwright "), r
