"""Generate, run the KiCad gate and verify the LDO example.

Set BOARDWRIGHT_ALL_EXAMPLES=1 for the full release check.

Needs KiCad's libraries, kicad-cli and Freerouting; skipped where they are missing.
"""

import os
import shutil

import pytest
from conftest import BOARDS, needs_freerouting, needs_kicad, needs_libs

from boardwright.cli import main

GATE_BOARDS = (sorted(p.parent.name for p in BOARDS.glob("*/board.py"))
               if os.environ.get("BOARDWRIGHT_ALL_EXAMPLES") == "1" else ["ldo_breakout"])


def _copy_board(tmp_path, name):
    # Keep relative paths to examples/libs/ for the custom-library board.
    d = tmp_path / "boards" / name
    shutil.copytree(BOARDS / name, d, ignore=shutil.ignore_patterns("out", "boardwright_out", ".libmerge"))
    shutil.copytree(BOARDS.parent / "libs", tmp_path / "libs")
    return d


@pytest.mark.kicad
@needs_libs
@needs_freerouting
@needs_kicad
@pytest.mark.parametrize("name", GATE_BOARDS)
def test_generate_gate_verify(tmp_path, name):
    board = _copy_board(tmp_path, name)
    assert main(["gen", str(board)]) == 0
    assert main(["check", str(board)]) == 0
    assert main(["verify", str(board)]) == 0
    assert (board / "out" / "gerbers").is_dir()


@needs_libs
@needs_freerouting
def test_generate_without_kicad(ldo_copy):
    pcb = ldo_copy / "ldo_breakout.kicad_pcb"
    pcb.unlink()
    assert main(["gen", str(ldo_copy)]) == 0
    from boardwright.model import Board
    from boardwright.preview import ratsnest

    b = Board(pcb)
    assert ratsnest(b, {z.net for z in b.zones}) == []


@needs_libs
def test_place_with_a_custom_library(tmp_path):
    d = _copy_board(tmp_path, "customlib_test")
    assert main(["place", str(d)]) == 0
    assert (d / "out" / "preview.svg").exists() or (d / "out" / "preview.png").exists()
    assert "Custom:MYLDO-3.3" in (d / "customlib_test.kicad_sch").read_text()
    pcb = (d / "customlib_test.kicad_pcb").read_text()           # every footprint linked to its symbol
    assert pcb.count("\n\t(footprint ") == pcb.count("\n\t\t(path ") > 0


@pytest.mark.kicad
@needs_libs
@needs_kicad
@pytest.mark.parametrize("spec", ['(MX, MY, 90)', '(MX, MY, 90, "B")'])
def test_module_keepout_matches_its_library_copy(tmp_path, spec):
    """KiCad's own check that a placed footprint (zones included) equals its library copy."""
    import json
    import subprocess

    from boardwright import env

    d = _copy_board(tmp_path, "esp32c3_min")
    b = d / "board.py"
    # a geometry case: turned, the module's decouplers miss their REVIEW limits, which place now checks (#47)
    b.write_text(b.read_text().replace('"U1": (MX, MY, 0),', f'"U1": {spec},') + "\nREVIEW = {}\n")
    assert main(["place", str(d)]) == 0
    report = tmp_path / "drc.json"
    subprocess.run([*env.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "-o", str(report),
                    str(d / "esp32c3_min.kicad_pcb")], check=True, capture_output=True)
    types = [v["type"] for v in json.loads(report.read_text())["violations"]]
    assert "lib_footprint_mismatch" not in types


@needs_libs
def test_place_refuses_a_placement_finding(ldo_copy, capsys):
    """`place` runs REVIEW's placement keys and exits 1 on a finding (#47):
    here C2's ground pad is nearer U1.2 than its +3V3 pad."""
    spec = ldo_copy / "board.py"
    spec.write_text(spec.read_text() + '\nREVIEW = {**globals().get("REVIEW", {}), "orient": [("C2", "U1.2")]}\n')
    assert main(["place", str(ldo_copy)]) == 1
    out = capsys.readouterr().out
    assert "FAIL placement" in out and "C2 is turned round" in out


NO_CONNECTS = '''
from boardwright.circuit import Circuit

NAME = "nano"
W, H = 80, 60
CIRCUIT = c = Circuit("nano")
pins = {n: None for n in range(1, 31)} | {4: "GND", 29: "GND", 27: "+5V"}
c.add("U1", "MCU_Module:Arduino_Nano_v3.x", "Nano", "Module:Arduino_Nano", pins)       # D1/TX and D0/RX
c.add("J1", "Connector_Generic:Conn_01x02", "5V", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
      {1: "+5V", 2: "GND"})
c.add("R1", "Device:R", "1k", "Resistor_SMD:R_0603_1608Metric", {1: "+5V", 2: None})   # pins with no name
c.add("Y1", "Device:Crystal", "16M", "Crystal:Crystal_HC49-4H_Vertical", {1: "GND", 2: None})     # named 1 and 2
c.add("R2", "Device:R", "4k7", "Resistor_SMD:R_0603_1608Metric", {1: "SDA/A4", 2: "+5V"})   # a net with / (#263)
c.add("R3", "Device:R", "4k7", "Resistor_SMD:R_0603_1608Metric", {1: "SDA/A4", 2: "GND"})
from boardwright.circuit import library_symbol                                              # stacked VBUS (#265)
USB = "Connector:USB_C_Receptacle_USB2.0_16P"
c.add("J2", USB, "USB", "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal",
      {p.number: ("GND" if p.name in ("GND", "SHIELD") else None) for p in library_symbol(USB).pins})
PLACE = {"U1": (12, 10, 0), "J1": (40, 10, 0), "R1": (50, 10, 0), "Y1": (50, 30, 0), "R2": (40, 45, 0),
         "R3": (50, 45, 0), "J2": (65, 30, 0)}
'''


@needs_libs
def test_place_names_no_connect_pads_as_kicad_does(tmp_path):
    """Schematic parity called each a net conflict (#261, #263, #265)."""
    (tmp_path / "board.py").write_text(NO_CONNECTS)
    assert main(["place", str(tmp_path)]) == 0
    pcb = (tmp_path / "nano.kicad_pcb").read_text()
    assert '"SDA/A4"' not in pcb and "unconnected-(J2-VBUS-PadB9)" not in pcb
    for net in ("unconnected-(U1-D1{slash}TX-Pad1)", "unconnected-(R1-Pad2)", "unconnected-(Y1-Pad2)", "SDA{slash}A4",
                "unconnected-(J2-VBUS-PadA4)"):
        assert f'"{net}"' in pcb, net


@pytest.mark.kicad
@needs_libs
@needs_kicad
def test_no_connect_pads_pass_schematic_parity(tmp_path):
    import json
    import subprocess

    from boardwright import env

    (tmp_path / "board.py").write_text(NO_CONNECTS)
    assert main(["place", str(tmp_path)]) == 0
    report = tmp_path / "drc.json"
    subprocess.run([*env.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity",
                    "-o", str(report), str(tmp_path / "nano.kicad_pcb")], check=True, capture_output=True)
    assert json.loads(report.read_text())["schematic_parity"] == []


MULTI_UNIT = '''
from boardwright.circuit import Circuit

NAME = "mu"
W, H = 50, 30
CIRCUIT = c = Circuit("mu")
SO8 = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
c.add("J1", "Connector_Generic:Conn_01x03", "IO", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
      {1: "+5V", 2: "GND", 3: "OUT"})
c.add("U1", "Amplifier_Operational:LM2904", "LM2904", SO8, {1: "OUT", 2: "OUT", 3: "GND"}, unit=1)
c.add("U1", "Amplifier_Operational:LM2904", "LM2904", SO8, {5: "GND", 6: None, 7: None}, unit=2)
c.add("U1", "Amplifier_Operational:LM2904", "LM2904", SO8, {4: "GND", 8: "+5V"}, unit=3)
PLACE = {"J1": (8, 15, 0), "U1": (30, 15, 0)}
'''


@needs_libs
def test_place_makes_one_footprint_of_a_part_added_unit_by_unit(tmp_path):
    """It made one per unit, and gen ended in an internal error (#264)."""
    (tmp_path / "board.py").write_text(MULTI_UNIT)
    assert main(["place", str(tmp_path)]) == 0
    pcb = (tmp_path / "mu.kicad_pcb").read_text()
    assert pcb.count('(property "Reference" "U1"') == 1
    assert '"unconnected-(U1B---Pad6)"' in pcb and '"unconnected-(U1-Pad7)"' in pcb


@pytest.mark.kicad
@needs_libs
@needs_kicad
def test_a_part_added_unit_by_unit_passes_schematic_parity(tmp_path):
    import json
    import subprocess

    from boardwright import env

    (tmp_path / "board.py").write_text(MULTI_UNIT)
    assert main(["place", str(tmp_path)]) == 0
    report = tmp_path / "drc.json"
    subprocess.run([*env.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity",
                    "-o", str(report), str(tmp_path / "mu.kicad_pcb")], check=True, capture_output=True)
    assert json.loads(report.read_text())["schematic_parity"] == []
