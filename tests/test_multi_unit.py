"""A part added unit by unit, as a dual op-amp's two amplifiers and its power
unit, is one part: one footprint with every unit's nets, each unit drawn
apart on the schematic, and a named no-connect pin's net with the unit's
letter, as KiCad names it (U1B-...). It was one footprint per unit, and gen
ended in an internal error (#264)."""

import re

import pytest
from conftest import needs_libs

from boardwright.circuit import Circuit, _nc_net, _unit_letter, write_schematic
from boardwright.errors import Usage

OPAMP, SO8 = "Amplifier_Operational:LM358", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"


def _dual(c):
    c.add("U1", OPAMP, "LM358", SO8, {1: "OUT", 2: "OUT", 3: "IN"}, unit=1)
    c.add("U1", OPAMP, "LM358", SO8, {5: "GND", 6: None, 7: None}, unit=2)
    c.add("U1", OPAMP, "LM358", SO8, {4: "GND", 8: "+5V"}, unit=3)


@pytest.mark.parametrize("unit,letter", [(1, "A"), (2, "B"), (26, "Z"), (27, "AA"), (28, "AB")])
def test_unit_letters_are_kicads(unit, letter):
    assert _unit_letter(unit) == letter


def test_a_named_pin_of_a_multi_unit_symbol_has_the_unit_letter():
    """Names from KiCad 10.0.8's netlist of a 14538 and an LM358 with units A and B."""
    assert _nc_net("U2", "10", "Q", 2) == "unconnected-(U2B-Q-Pad10)"
    assert _nc_net("U1", "6", "-", 2) == "unconnected-(U1B---Pad6)"
    assert _nc_net("U1", "7", "", 2) == "unconnected-(U1-Pad7)"             # no name, no letter
    assert _nc_net("R1", "2", "", 0) == "unconnected-(R1-Pad2)"


def test_a_second_add_must_be_another_unit_of_the_same_part():
    c = Circuit("t")
    c.add("U1", OPAMP, "LM358", SO8, {1: "OUT", 2: "OUT", 3: "IN"}, unit=1)
    with pytest.raises(Usage, match="unit 1 is added twice"):
        c.add("U1", OPAMP, "LM358", SO8, {1: "X"}, unit=1)
    with pytest.raises(Usage, match="added twice as different parts"):
        c.add("U1", OPAMP, "LM358", "Package_DIP:DIP-8_W7.62mm", {5: "GND"}, unit=2)


@needs_libs
def test_each_unit_is_drawn_apart_with_its_letter(tmp_path):
    c = Circuit("t")
    _dual(c)
    write_schematic(c, tmp_path / "t.kicad_sch")
    t = (tmp_path / "t.kicad_sch").read_text()
    at = re.findall(r'\n\t\(symbol\n\t\t\(lib_id "Amplifier_Operational:LM358"\)\n\t\t\(at ([-\d.]+ [-\d.]+)', t)
    assert len(at) == 3 and len(set(at)) == 3, at
    assert {pad: net for _r, pad, net in c.nc_nets} == {"6": "unconnected-(U1B---Pad6)", "7": "unconnected-(U1-Pad7)"}


@needs_libs
def test_the_board_has_one_footprint_with_every_units_nets(tmp_path):
    from boardwright import board, env
    from boardwright.model import Board
    from boardwright.project import vendor_libs
    c = Circuit("t")
    _dual(c)
    with env.library_scope():
        env.use_libraries()
        vendor_libs(c, tmp_path)
        write_schematic(c, tmp_path / "t.kicad_sch")
        board.create(tmp_path / "t.kicad_sch", tmp_path / "t.kicad_pcb", 30, 20, 2, c)
    b = Board(tmp_path / "t.kicad_pcb")
    assert [f.reference for f in b.footprints] == ["U1"]
    assert {p.num: p.net for p in b.pads if p.net} == {"1": "OUT", "2": "OUT", "3": "IN", "5": "GND", "4": "GND", "8": "+5V"}


@needs_libs
def test_one_pin_given_two_nets_by_two_units_is_refused(tmp_path):
    """Before the schematic is written, so place and gen exit 64, not 2."""
    c = Circuit("t")
    c.add("U1", OPAMP, "LM358", SO8, {1: "OUT", 2: "OUT", 3: "IN"}, unit=1)
    c.add("U1", OPAMP, "LM358", SO8, {5: "GND", 6: None, 7: None}, unit=2)
    c.add("U1", OPAMP, "LM358", SO8, {4: "GND", 8: "+5V"}, unit=3)
    c.parts[0].pins["4"] = "VEE"                    # pin 4 is unit 3's, given again by unit 1
    with pytest.raises(Usage, match="U1 pin 4 is given two nets by two units, VEE and GND"):
        write_schematic(c, tmp_path / "t.kicad_sch")
    assert not (tmp_path / "t.kicad_sch").exists()


def _two_units_and_a_shared_pin(lib):
    """Test symbol DUAL: units 1 and 2 with pins 1 and 2, and pin 3 on every unit (unit 0)."""
    f = "(effects (font (size 1.27 1.27)))"
    pin = lambda n, y: f'(pin passive line (at -5.08 {y} 0) (length 2.54) (name "P{n}" {f}) (number "{n}" {f}))'  # noqa: E731
    (lib / "Prb.kicad_sym").write_text(
        '(kicad_symbol_lib (version 20251024) (generator "t")\n(symbol "DUAL" (exclude_from_sim no) (in_bom yes) (on_board yes)'
        f' (property "Reference" "U" (at 0 7.62 0) {f}) (property "Value" "DUAL" (at 0 -10.16 0) {f})'
        f' (property "Footprint" "" (at 0 0 0) (hide yes) {f}) (property "Datasheet" "" (at 0 0 0) (hide yes) {f})'
        f'\n\t(symbol "DUAL_0_1"\n\t\t{pin(3, -5.08)})'
        f'\n\t(symbol "DUAL_1_1"\n\t\t{pin(1, 0)})'
        f'\n\t(symbol "DUAL_2_1"\n\t\t{pin(2, 0)})'
        "))\n")


@needs_libs
def test_a_pin_on_every_unit_is_wired_on_every_unit(tmp_path):
    """A pin on every unit (unit 0) is given once, by any unit, and wired on each
    unit that draws it. It was wired on unit 1 only, and KiCad's ERC put the pad
    on two nets."""
    from boardwright import env
    from boardwright.project import merge_libs
    lib = tmp_path / "lib"
    lib.mkdir()
    _two_units_and_a_shared_pin(lib)
    fp = "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical"
    c = Circuit("t")
    c.add("U1", "Prb:DUAL", "D", fp, {1: "A", 3: "GND"}, unit=1)
    c.add("U1", "Prb:DUAL", "D", fp, {2: "B"}, unit=2)
    with env.library_scope():
        merge_libs([lib], tmp_path)
        write_schematic(c, tmp_path / "t.kicad_sch")
        assert (tmp_path / "t.kicad_sch").read_text().count('(global_label "GND"') == 2
        given_by_2 = Circuit("t")
        given_by_2.add("U1", "Prb:DUAL", "D", fp, {1: "A"}, unit=1)
        given_by_2.add("U1", "Prb:DUAL", "D", fp, {2: "B", 3: "GND"}, unit=2)
        write_schematic(given_by_2, tmp_path / "u.kicad_sch")
        assert (tmp_path / "u.kicad_sch").read_text().count('(global_label "GND"') == 2
        open_ = Circuit("t")
        open_.add("U1", "Prb:DUAL", "D", fp, {1: "A", 3: None}, unit=1)
        open_.add("U1", "Prb:DUAL", "D", fp, {2: "B"}, unit=2)
        with pytest.raises(Usage, match="U1 pin 3 is drawn on units 1, 2, and KiCad has no way to leave"):
            write_schematic(open_, tmp_path / "v.kicad_sch")


@needs_libs
def test_check_parts_counts_a_parts_units_together(tmp_path, capsys):
    from boardwright import env
    from boardwright.build import check_parts
    from boardwright.project import vendor_libs
    c = Circuit("t")
    _dual(c)
    with env.library_scope():
        env.use_libraries()
        vendor_libs(c, tmp_path)
        check_parts(c, tmp_path)
    assert "have no symbol pin" not in capsys.readouterr().out
