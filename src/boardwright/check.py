"""The KiCad gate for a generated board: ERC, netlist, DRC, fab outputs, plots.

    boardwright check <board dir>            every step
    boardwright check <board dir> --quick    DRC and copper plots only

Writes into <board dir>/out/. DRC runs at every severity with schematic parity,
refills the zones and saves the board, so the board file holds filled pours.
`boardwright verify` then reads what this wrote.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from . import env
from .errors import Outcome, Usage

SCH_OUT = ("erc.json", "netlist.xml", "bom.csv", "schematic.pdf")
_SVG = ["pcb", "export", "svg", "--exclude-drawing-sheet", "--page-size-mode", "2", "--mode-single"]


def own_out(out: Path) -> None:
    """Refuse an out/ that isn't boardwright's: check writes there, and a build
    deletes it (#266). place always leaves placement.json, check drc.json, and a
    build that fails early the kept schematic reports."""
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise Usage(f"{out} is not a folder of its own; boardwright replaces out/. Move it. Nothing was changed.")
    ours = any((out / n).exists() for n in ("placement.json", "drc.json")) or all((out / n).exists() for n in SCH_OUT)
    if not ours and any(p.is_symlink() or not p.is_dir() for p in out.rglob("*")):
        raise Usage(f"{out} holds files boardwright didn't write; boardwright replaces out/. Move them. Nothing was changed.")


def _name(d: Path) -> str:
    """The board's NAME: a build names the files by it, and the folder's name can
    be an older board's (#266). The folder's name where board.py gives none."""
    f = d / "board.py"
    if not f.exists():
        return d.name
    try:
        return getattr(env.load_source(f, "board_def"), "NAME", None) or d.name
    except Outcome:                                 # boardwright's own: a missing library, say
        raise
    except (Exception, SystemExit) as e:            # a script's sys.exit(0) would read as a pass
        raise Usage(f"{f} does not load, so the board's name is unknown: {type(e).__name__}: {e}") from e


def steps(d: Path, quick: bool = False) -> list[list[str]]:
    n = _name(d)
    pcb, sch, o = str(d / f"{n}.kicad_pcb"), str(d / f"{n}.kicad_sch"), d / "out"
    s = [
        ["pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity",
         "--refill-zones", "--save-board", "-o", str(o / "drc.json"), pcb],
        [*_SVG, "--layers", "F.Cu,Edge.Cuts", "-o", str(o / "F_Cu.svg"), pcb],
        [*_SVG, "--layers", "B.Cu,Edge.Cuts", "-o", str(o / "B_Cu.svg"), pcb],
    ]
    if not quick:
        s += [
            ["sch", "erc", "--format", "json", "--severity-all", "-o", str(o / "erc.json"), sch],
            ["sch", "export", "netlist", "--format", "kicadxml", "-o", str(o / "netlist.xml"), sch],
            ["pcb", "export", "gerbers", "-o", f"{o / 'gerbers'}/", pcb],
            ["pcb", "export", "drill", "-o", f"{o / 'gerbers'}/", pcb],
            ["sch", "export", "bom", "-o", str(o / "bom.csv"), sch],
            ["pcb", "export", "pos", "--format", "csv", "--units", "mm", "-o", str(o / "cpl.csv"), pcb],
            ["sch", "export", "pdf", "-o", str(o / "schematic.pdf"), sch],
            ["pcb", "render", "--side", "top", "--width", "1600", "--height", "1250",
             "-o", str(o / "top.png"), pcb],
        ]
    return s


def check(d: Path, quick: bool = False) -> int:
    own_out(d / "out")
    todo = steps(d, quick)
    cli = env.kicad_cli()
    (d / "out" / "gerbers").mkdir(parents=True, exist_ok=True)
    for s in todo:
        r = subprocess.run([*cli, *s], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"FAILED: {' '.join([*cli, *s])}\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
            return 4
        print("ok  ", " ".join(s[:3]))
    return 0


def cli(argv: list[str]) -> int:
    if not argv:
        raise Usage(__doc__)
    return check(Path(argv[0]).resolve(), "--quick" in argv[1:])
