"""A generated board stores a "/" in a net's name as {slash}, as KiCad does,
or schematic parity reports a net conflict on every pad of the net (#263).
Every board.py key that names the net must then name the same one."""

from boardwright import build

BOARD = '''
from boardwright.circuit import Circuit

NAME = "s"
W, H = 40, 30
CIRCUIT = c = Circuit("s")
c.add("R1", "Device:R", "1k", "Resistor_SMD:R_0603_1608Metric", {1: "SDA/A4", 2: "GND"})
c.add("R2", "Device:R", "1k", "Resistor_SMD:R_0603_1608Metric", {1: "SDA/A4", 2: None})
c.pwr_flags = ["SDA/A4"]
PLACE = {"R1": (10, 10, 0), "R2": (20, 10, 0)}
TRACKS = [("SDA/A4", [(1, 1), (2, 1)], 0.25, "F.Cu")]
VIAS = [("SDA/A4", 3, 3)]
ZONES = [("SDA/A4", "F.Cu", [(0, 0), (1, 0), (1, 1)])]
POURS = [("GND", ("F.Cu", "B.Cu")), ("SDA/A4", ("B.Cu",))]
PLANES = {"In1.Cu": "SDA/A4"}
ROUTE_SKIP = ["SDA/A4"]
CLASSES = {"Default": (0.2, 0.25, 0.6, 0.3), "Bus": (0.2, 0.3, 0.6, 0.3, ["SDA/A4"])}
'''
NET = "SDA{slash}A4"


def test_every_key_names_the_net_as_kicad_stores_it(tmp_path):
    (tmp_path / "board.py").write_text(BOARD)
    m = build.load(tmp_path)
    assert m.CIRCUIT.parts[0].pins == {"1": NET, "2": "GND"} and m.CIRCUIT.parts[1].pins["2"] is None
    assert m.CIRCUIT.pwr_flags == [NET]
    assert [r[0] for r in m.TRACKS + m.VIAS + m.ZONES] == [NET] * 3
    assert m.POURS == [("GND", ("F.Cu", "B.Cu")), (NET, ("B.Cu",))]
    assert m.PLANES == {"In1.Cu": NET} and m.ROUTE_SKIP == [NET]
    assert m.CLASSES == {"Default": (0.2, 0.25, 0.6, 0.3), "Bus": (0.2, 0.3, 0.6, 0.3, [NET])}
    assert m.TRACKS[0][1:] == ([(1, 1), (2, 1)], 0.25, "F.Cu")


def test_a_stored_name_is_kept(tmp_path):
    (tmp_path / "board.py").write_text(BOARD.replace("SDA/A4", NET))
    assert build.load(tmp_path).CIRCUIT.parts[0].pins["1"] == NET
