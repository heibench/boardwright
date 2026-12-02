"""Net names as a board stores them and as KiCad shows them (#223, #233).

KiCad stores a "/" inside a net's name as {slash} (/ESTOP{slash}D2, a root
label ESTOP/D2), and shows it with "/" in its DRC report and XML netlist
(/ESTOP/D2). A name taken from either, typed into a spec or a command, names
the same net here.
"""

from __future__ import annotations

import sys

from .errors import Usage

_noted: set[str] = set()


def shown(net: str) -> str:
    """A net's name as KiCad shows it, in its DRC report and XML netlist: {slash} as /."""
    return net.replace("{slash}", "/")


def stored(name: str, known: set[str]) -> str:
    """The board's own name for a net named as the board stores it or as KiCad
    shows it. The stored name wins: /ESTOP/D2 stored so (a label D2 on sheet
    ESTOP) is that net even when a root label ESTOP/D2, stored
    /ESTOP{slash}D2, shows the same way; a note says so. A shown name that two
    stored nets share, neither stored so, is refused. A name no net has is
    returned as given, for the caller to judge."""
    same = sorted(k for k in known if k != name and shown(k) == name)
    if name in known:
        if same and name not in _noted:                 # once per name, not once per review key
            _noted.add(name)
            print(f"note: {name!r} is the net stored so; {', '.join(map(repr, same))} shows the same way",
                  file=sys.stderr)
        return name
    if len(same) == 1:
        return same[0]
    if same:
        raise Usage(f"net {name!r} could be {' or '.join(repr(h) for h in same)}: name it as the board stores it "
                    "(see `existing nets`). Nothing changed.")
    return name


def resolve(name: str, known: set[str], what: str = "") -> str:
    """stored(), refusing a name no net has rather than acting on nothing."""
    net = stored(name, known)
    if net not in known:
        raise Usage(f"no net {name!r}{f' ({what})' if what else ''} (see `existing nets`)")
    return net


def named(net: str, known: set[str]) -> str:
    """How to print a net: as KiCad shows it, unless another net shows the same
    way, when the stored name is the one that types back in as this net."""
    s = shown(net)
    return s if s == net or not any(k != net and shown(k) == s for k in known) else net


def matches(net: str, pattern: str) -> bool:
    """A shell pattern against a net's stored or shown name."""
    import fnmatch
    return fnmatch.fnmatchcase(net, pattern) or fnmatch.fnmatchcase(shown(net), pattern)
