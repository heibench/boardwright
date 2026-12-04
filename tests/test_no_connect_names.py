"""A generated board names a no-connect pad's net as KiCad does, or schematic
parity reports a net conflict (#261). The names here are from KiCad 10.0's own
netlist of a schematic with these parts."""

import pytest

from boardwright.circuit import _nc_net


@pytest.mark.parametrize("ref,num,name,net", [
    ("U1", "1", "D1/TX", "unconnected-(U1-D1{slash}TX-Pad1)"),      # Arduino_Nano_v3.x
    ("U1", "3", "~{RESET}", "unconnected-(U1-~{RESET}-Pad3)"),
    ("U1", "1", "A B", "unconnected-(U1-A_B-Pad1)"),                 # a space, in custom libraries only
    ("J2", "2", "Pin_2", "unconnected-(J2-Pin_2-Pad2)"),
    ("R1", "2", "", "unconnected-(R1-Pad2)"),                        # Device:R
    ("R1", "2", "~", "unconnected-(R1-Pad2)"),                       # the same in an older library
    ("Y1", "2", "2", "unconnected-(Y1-Pad2)"),                       # Device:Crystal
])
def test_a_no_connect_net_is_named_as_kicad_names_it(ref, num, name, net):
    assert _nc_net(ref, num, name) == net
