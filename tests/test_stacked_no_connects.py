"""Pins stacked at one point in a symbol are one net in KiCad, named by the
least of the pins' own unconnected-(...) names as text, in the stored form,
unless they are of type no_connect, which KiCad keeps apart. A generated board gave each pad its own net, and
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


def _symbol(name, a, b):
    """A test symbol whose pins a and b, (name, number), are stacked, with two pins apart."""
    f = "(effects (font (size 1.27 1.27)))"
    pins = [(a, -5.08, 0, 0), (b, -5.08, 0, 0), (("P3", "3"), 5.08, 0, 180), (("P4", "4"), 5.08, -2.54, 180)]
    return (f'(symbol "{name}" (exclude_from_sim no) (in_bom yes) (on_board yes)'
            f' (property "Reference" "U" (at 0 7.62 0) {f}) (property "Value" "{name}" (at 0 -10.16 0) {f})'
            f' (property "Footprint" "" (at 0 0 0) (hide yes) {f}) (property "Datasheet" "" (at 0 0 0) (hide yes) {f})'
            f'\n\t(symbol "{name}_1_1"\n\t\t' + "\n\t\t".join(              # one pin a line, as KiCad writes them
                f'(pin passive line (at {x} {y} {ang}) (length 2.54) (name "{n}" {f}) (number "{num}" {f}))'
                for (n, num), x, y, ang in pins) + "))")


# each stack's net as KiCad 10.0.8's netlist names it, a probe placed by place
NAMED = [("NAMES", ("ZZZ", "1"), ("AAA", "2"), "unconnected-(U1-AAA-Pad2)"),        # the name before the number
         ("NONAME", ("~", "1"), ("A", "2"), "unconnected-(U1-A-Pad2)"),
         ("SLASH", ("A_C", "1"), ("A/B", "2"), "unconnected-(U1-A_C-Pad1)"),        # A{slash}B sorts after A_C
         ("TEXTORD", ("G", "9"), ("G", "10"), "unconnected-(U1-G-Pad10)")]          # "10" before "9"


@needs_libs
@pytest.mark.parametrize("name,a,b,net", NAMED)
def test_an_open_stack_is_named_as_kicad_names_it(tmp_path, name, a, b, net):
    from boardwright import env
    from boardwright.project import merge_libs
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "Prb.kicad_sym").write_text('(kicad_symbol_lib (version 20251024) (generator "t")\n'
                                       + _symbol(name, a, b) + ")\n")
    c = Circuit("t")
    c.add("U1", f"Prb:{name}", "x", "Connector_PinHeader_2.54mm:PinHeader_1x10_P2.54mm_Vertical",
          {a[1]: None, b[1]: None, "3": None, "4": None})
    with env.library_scope():
        merge_libs([lib], tmp_path)
        write_schematic(c, tmp_path / "t.kicad_sch")
    assert {net_ for _r, pad, net_ in c.nc_nets if pad in (a[1], b[1])} == {net}


def test_verify_still_flags_open_pins_of_two_parts_that_kicad_joins(tmp_path):
    """Hidden power pins left open on two parts join a global net by name."""
    c = Circuit("t")
    c.add("U1", "L:S", "x", "F", {"1": None, "2": "GND"})
    c.add("U2", "L:S", "x", "F", {"1": None, "2": "GND"})
    xml = _netlist(tmp_path, {"VDDZ": [("U1", "1"), ("U2", "1")], "GND": [("U1", "2"), ("U2", "2")]})
    assert any("VDDZ" in p and "was not declared" in p for p in verify.compare(c, xml))
