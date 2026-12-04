"""place and gen deleted everything in the board's folder but six names, .git
included, and overwrote a library kept in libs/ (#266). clean() runs here only
on folders the test makes."""

import pytest

from boardwright import build
from boardwright.errors import Usage


def _tree(d):
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file() and not p.is_symlink()}


@pytest.fixture
def board(tmp_path):
    """A board's folder after a build, with a repo and the user's own files in it."""
    for f in ("board.py", "b.kicad_sch", "b.kicad_pcb", "b.kicad_pro", "b.kicad_prl", "out/placement.json",
              "out/gerbers/b.gbr", "libs/Device.kicad_sym", ".git/HEAD", "datasheets/x.pdf", "mylib/M.kicad_sym",
              "b.kicad_dru", "other.kicad_pcb", "script.py", "notes.txt"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text(f)
    return tmp_path


def test_a_build_removes_only_what_a_build_writes(board):
    before = _tree(board)
    build.clean(board, "b")
    gone = set(before) - set(_tree(board))
    assert gone == {"b.kicad_sch", "b.kicad_pcb", "b.kicad_pro", "b.kicad_prl", "out/placement.json", "out/gerbers/b.gbr"}


def test_an_out_folder_boardwright_did_not_write_is_refused(board):
    for f in ("placement.json", "gerbers/b.gbr"):
        (board / "out" / f).unlink()
    (board / "out" / "gerbers").rmdir()
    (board / "out" / "firmware.bin").write_text("mine")
    before = _tree(board)
    with pytest.raises(Usage, match="didn't write"):
        build.clean(board, "b")
    assert _tree(board) == before


def test_an_out_symlink_is_refused(board, tmp_path_factory):
    import shutil
    shutil.rmtree(board / "out")
    away = tmp_path_factory.mktemp("away")
    (away / "placement.json").write_text("{}")
    (board / "out").symlink_to(away)
    before = _tree(board)
    with pytest.raises(Usage, match="not a folder of its own"):
        build.clean(board, "b")
    assert _tree(board) == before and (away / "placement.json").exists()


def test_an_empty_out_folder_is_replaced(tmp_path):
    """A build that failed early leaves one."""
    (tmp_path / "out").mkdir()
    build.clean(tmp_path, "b")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("libs", ["libs", "libs/mine", "./libs/../libs"])
def test_a_library_kept_in_libs_is_refused(tmp_path, libs):
    (tmp_path / "libs" / "mine").mkdir(parents=True)
    (tmp_path / "libs" / "Mine.kicad_sym").write_text("mine")
    (tmp_path / "board.py").write_text(f"NAME = 'b'\nLIBS = [{libs!r}]\n")
    before = _tree(tmp_path)
    with pytest.raises(Usage, match="keep your libraries in another folder"):
        build.load(tmp_path)
    assert _tree(tmp_path) == before
