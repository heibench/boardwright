"""Pins stacked at one point in a symbol are one net in KiCad, named after the
pin whose number sorts first as text, unless they are of type no_connect,
which KiCad keeps apart. A generated board gave each pad its own net, and
schematic parity and verify both failed (#265)."""

import pytest
from conftest import needs_libs

from boardwright import verify
from boardwright.circuit import Circuit, library_symbol, write_schematic
from boardwright.errors import Usage

USB = ("Connector:USB_C_Receptacle_USB2.0_16P", "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal")


def _all_open(lid):
    return {p.number: None for p in library_symbol(lid).pins}


@needs_libs
def test_an_open_stack_is_one_net_named_as_kicad_names_it(tmp_path):
    c = Circuit("t")
    c.add("J1", USB[0], "USB", USB[1], _all_open(USB[0]))
    write_schematic(c, tmp_path / "t.kicad_sch")
    nets = {pad: net for _ref, pad, net in c.nc_nets}
    assert {nets[p] for p in ("A4", "A9", "B4", "B9")} == {"unconnected-(J1-VBUS-PadA4)"}
    assert {nets[p] for p in ("A1", "A12", "B1", "B12")} == {"unconnected-(J1-GND-PadA1)"}   # "A12" sorts before "B1"


@needs_libs
def test_stacked_pins_of_type_no_connect_stay_apart(tmp_path):
    c = Circuit("t")
    pins = _all_open("Memory_EEPROM:DS2431P") | {"1": "GND"}
    c.add("U1", "Memory_EEPROM:DS2431P", "x", "Package_SO_J-Lead:TSOC-6_3.76x3.94mm_P1.27mm", pins)
    write_schematic(c, tmp_path / "t.kicad_sch")
    assert {pad: net for _r, pad, net in c.nc_nets if pad in "3456"} == {
        n: f"unconnected-(U1-NC-Pad{n})" for n in "3456"}


@needs_libs
@pytest.mark.parametrize("a9", [None, "GND"])
def test_a_stack_with_two_nets_or_a_net_and_an_open_pin_is_refused(tmp_path, a9):
    c = Circuit("t")
    c.add("J1", USB[0], "USB", USB[1], _all_open(USB[0]) | {"A4": "+5V", "A9": a9})
    with pytest.raises(Usage, match="pins A4, A9, B4, B9 are stacked"):
        write_schematic(c, tmp_path / "t.kicad_sch")
    assert not (tmp_path / "t.kicad_sch").exists()


def _netlist(tmp_path, nets):
    xml = "<export><components>" + "".join(
        f'<comp ref="{r}"><footprint>F</footprint></comp>' for r in sorted({r for m in nets.values() for r, _p in m}))
    xml += "</components><nets>" + "".join(
        f'<net name="{n}">' + "".join(f'<node ref="{r}" pin="{p}"/>' for r, p in m) + "</net>" for n, m in nets.items())
    (tmp_path / "n.xml").write_text(xml + "</nets></export>")
    return tmp_path / "n.xml"


def test_verify_accepts_a_kicad_net_of_open_pins_only(tmp_path):
    c = Circuit("t")
    c.add("J1", "L:S", "x", "F", {"A4": None, "A9": None, "1": "GND", "2": "GND"})
    xml = _netlist(tmp_path, {"unconnected-(J1-VBUS-PadA4)": [("J1", "A4"), ("J1", "A9")],
                              "GND": [("J1", "1"), ("J1", "2")]})
    assert verify.compare(c, xml) == []


def test_verify_still_flags_an_open_pin_joined_to_a_net(tmp_path):
    c = Circuit("t")
    c.add("J1", "L:S", "x", "F", {"A4": None, "1": "GND", "2": "GND"})
    xml = _netlist(tmp_path, {"GND": [("J1", "1"), ("J1", "2"), ("J1", "A4")]})
    assert any("was not declared" in p for p in verify.compare(c, xml))
