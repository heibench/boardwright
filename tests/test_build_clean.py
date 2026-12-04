"""place and gen deleted everything in the board's folder but six names, .git
included, and overwrote a library kept in libs/ (#266). clean() runs here only
on folders the test makes."""

import pytest

from boardwright import build
from boardwright.errors import EnvironmentFault, Usage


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
    for f in ("firmware.bin", "bom.csv", "gerbers/mine.gbr"):           # names any KiCad user may have
        (board / "out" / f).parent.mkdir(exist_ok=True)
        (board / "out" / f).write_text("mine")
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


def test_an_out_that_is_a_file_is_refused(tmp_path):
    (tmp_path / "out").write_text("mine")
    with pytest.raises(Usage, match="not a folder of its own"):
        build.clean(tmp_path, "b")
    assert (tmp_path / "out").read_text() == "mine"


@pytest.mark.parametrize("keep", [build.SCH_OUT, ("drc.json",), ("gerbers/",)])
def test_an_out_folder_left_by_a_partial_run_is_replaced(tmp_path, keep):
    """A build that failed after keeping the schematic reports; check alone; check that failed at once."""
    (tmp_path / "out").mkdir()
    for n in keep:
        (tmp_path / "out" / n).mkdir() if n.endswith("/") else (tmp_path / "out" / n).write_text("x")
    build.clean(tmp_path, "b")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("link", ["libs", "libs/M.kicad_sym", "libs/M.pretty", "libs/P.pretty/F.kicad_mod", "sym-lib-table", "fp-lib-table"])
def test_a_link_where_a_build_writes_is_refused(board, tmp_path_factory, link):
    """Written through, it lost the user's file behind it."""
    if link == "libs":
        (board / "libs" / "Device.kicad_sym").unlink()
        (board / "libs").rmdir()
    (board / link).parent.mkdir(exist_ok=True)
    (board / link).symlink_to(tmp_path_factory.mktemp("away"))
    before = _tree(board)
    with pytest.raises(Usage, match="is a link"):
        build.clean(board, "b")
    assert _tree(board) == before


@pytest.mark.parametrize("entry", [".", ".."])
def test_a_libs_entry_around_libs_skips_it(tmp_path, entry, monkeypatch):
    """`LIBS = ["."]` found the user's libs/Mine.kicad_sym, and the build wrote over it."""
    from boardwright import env, project
    stock = tmp_path / "stock"
    stock.mkdir()
    monkeypatch.setattr(project, "_dirs", lambda: (stock, stock))
    monkeypatch.setattr(env, "use_libraries", lambda sym, fp: None)
    d = tmp_path / "in" / "b"
    for f in ("libs/Mine.kicad_sym", "Beside.kicad_sym"):
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text(f)
    project.merge_libs([(d / entry).resolve()], d)
    assert [p.name for p in (d / ".libmerge" / "symbols").iterdir()] == ["Beside.kicad_sym"]


def test_check_refuses_an_out_folder_boardwright_did_not_write(tmp_path, monkeypatch):
    """It wrote drc.json there, so the next place took the folder for a build's and deleted it."""
    from boardwright import check, env
    monkeypatch.setattr(env, "kicad_cli", lambda: pytest.fail("ran KiCad"))
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "thesis.odt").write_text("mine")
    with pytest.raises(Usage, match="didn't write"):
        check.check(tmp_path)
    assert _tree(tmp_path) == {"out/thesis.odt": b"mine"}


def test_an_out_folder_holding_only_a_link_is_refused(tmp_path, tmp_path_factory):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "data").symlink_to(tmp_path_factory.mktemp("away"))
    with pytest.raises(Usage, match="didn't write"):
        build.clean(tmp_path, "b")
    assert (tmp_path / "out" / "data").is_symlink()


def test_a_link_in_libs_a_build_does_not_write_to_is_left(board, tmp_path_factory):
    (board / "libs" / "3dmodels").symlink_to(tmp_path_factory.mktemp("away"))
    build.clean(board, "b")
    assert (board / "libs" / "3dmodels").is_symlink()


def test_check_without_a_board_py_name_uses_the_folder(tmp_path):
    """An existing project's board.py may be something else."""
    from boardwright import check
    assert check._name(tmp_path) == tmp_path.name
    for text in ("LED = 13\n", "NAME = None\n"):
        (tmp_path / "board.py").write_text(text)
        assert check._name(tmp_path) == tmp_path.name
    for text in ("import digitalio_nope\n", "import sys; sys.exit(0)\n"):     # exit 0 was a pass with nothing checked
        (tmp_path / "board.py").write_text(text)
        with pytest.raises(Usage, match="does not load"):
            check._name(tmp_path)
    (tmp_path / "board.py").write_text("from boardwright.errors import EnvironmentFault\nraise EnvironmentFault('no libraries')\n")
    with pytest.raises(EnvironmentFault):
        check._name(tmp_path)


def test_check_reads_the_board_board_py_names(tmp_path):
    """After NAME changed, check tested and exported the old board still in the folder."""
    from boardwright import check
    d = tmp_path / "old"
    d.mkdir()
    (d / "board.py").write_text("NAME = 'new'\n")
    files = {a for s in check.steps(d) for a in s if a.endswith((".kicad_pcb", ".kicad_sch"))}
    assert files == {str(d / "new.kicad_pcb"), str(d / "new.kicad_sch")}


@pytest.mark.parametrize("libs", ["libs", "libs/mine", "./libs/../libs", "link"])
def test_a_library_kept_in_libs_is_refused(tmp_path, libs):
    (tmp_path / "libs" / "mine").mkdir(parents=True)
    (tmp_path / "link").symlink_to(tmp_path / "libs" / "mine")
    (tmp_path / "libs" / "Mine.kicad_sym").write_text("mine")
    (tmp_path / "board.py").write_text(f"NAME = 'b'\nLIBS = [{libs!r}]\n")
    before = _tree(tmp_path)
    with pytest.raises(Usage, match="keep your libraries in another folder"):
        build.load(tmp_path)
    assert _tree(tmp_path) == before
