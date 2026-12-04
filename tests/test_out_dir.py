"""boardwright_out/ carries a .gitignore, so a project's `git status` stays
clean after any boardwright step, all but the accepted DRC baseline (#237).
Even `existing DIR info`, which only reads, left it untracked."""

import errno
import os
import subprocess

import pytest

from boardwright import env, existing


def _git(d, *args):
    return subprocess.run(["git", "-C", str(d), *args], capture_output=True, text=True, check=True).stdout


def test_a_step_leaves_the_project_clean_but_for_the_baseline(ldo_copy):
    _git(ldo_copy, "init", "-q")
    _git(ldo_copy, "add", "-A")
    _git(ldo_copy, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
    o = existing.out_dir(ldo_copy)
    (o / "preview.png").write_bytes(b"x")
    (o / "staged").mkdir()
    (o / "staged" / "drc.json").write_text("{}")
    assert _git(ldo_copy, "status", "--porcelain") == ""
    (o / "drc_baseline.json").write_text("{}")
    assert _git(ldo_copy, "status", "--porcelain", "-uall") == "?? boardwright_out/drc_baseline.json\n"


def test_a_gitignore_already_there_is_kept(tmp_path):
    (tmp_path / "boardwright_out").mkdir()
    (tmp_path / "boardwright_out" / ".gitignore").write_text("mine\n")
    env.out_dir(tmp_path / "boardwright_out")
    assert (tmp_path / "boardwright_out" / ".gitignore").read_text() == "mine\n"


def test_an_existing_folder_without_one_gets_one(tmp_path):
    (tmp_path / "boardwright_out").mkdir()
    env.out_dir(tmp_path / "boardwright_out")
    assert (tmp_path / "boardwright_out" / ".gitignore").read_text() == env.OUT_GITIGNORE


def test_update_and_live_make_it_with_the_gitignore(ldo_copy, tmp_path, monkeypatch):
    import pytest

    from boardwright import live, update
    from boardwright.errors import EnvironmentFault
    monkeypatch.setenv("BOARDWRIGHT_KICAD_CLI", "/nonexistent/kicad-cli")
    with pytest.raises(EnvironmentFault):             # exporting the netlist needs KiCad; the folder comes first
        update._netlist(ldo_copy, ldo_copy / "ldo_breakout.kicad_pcb", None)
    assert (ldo_copy / "boardwright_out" / ".gitignore").read_text() == env.OUT_GITIGNORE

    class NoProject:
        def get_project(self):
            raise RuntimeError("no project")
    monkeypatch.chdir(tmp_path)
    assert live._out_default(NoProject()) == tmp_path / "boardwright_out"
    assert (tmp_path / "boardwright_out" / ".gitignore").read_text() == env.OUT_GITIGNORE


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes through a read-only mode")
def test_a_folder_it_cannot_write_is_used_without_one(tmp_path):
    """verify, which only reads, failed on a boardwright_out made by another user."""
    o = tmp_path / "boardwright_out"
    o.mkdir()
    o.chmod(0o555)
    try:
        assert env.out_dir(o) == o
        assert not (o / ".gitignore").exists()
    finally:
        o.chmod(0o755)


def test_a_full_disk_fails_loudly_and_leaves_no_part_file(tmp_path, monkeypatch):
    from pathlib import Path
    real = Path.write_text

    def full(self, *a, **k):
        if self.name == ".gitignore":
            real(self, "*\n")                       # part written, then the disk fills
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "write_text", full)
    with pytest.raises(OSError):
        env.out_dir(tmp_path / "boardwright_out")
    assert not (tmp_path / "boardwright_out" / ".gitignore").exists()
