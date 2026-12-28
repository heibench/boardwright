"""The shape of a REVIEW spec, checked before anything is judged (#249).

A wrong shape was Python's own error and "internal error", exit 2, and a
misspelt key was ignored, so the check it meant never ran and the review
passed. Each key's shape is the one its check unpacks; NETS is a net name or
pattern, or a list, tuple or set of them. A key set to None or False is off,
as `if spec.get(key)` already read it for several keys.
"""

from __future__ import annotations

import difflib

from .errors import Usage

NUM, STR, NETS, STRS, ORDERED, PAIRS = "number", "name", "nets", "names", "ordered names", "pairs"

# key -> its value: one type, ("dict", key label, value label), or the labels of a list's entries
_ROW = {
    "near": [("PAD", STR), ("PAD", STR), ("mm", NUM)],
    "orient": [("CAP", STR), ("PIN", STR)],
    "balance": [("PART", STR), ("PIN_A", STR), ("PIN_B", STR), ("mm", NUM)],
    "fronts": [("IC", STR), ("mm", NUM)],
    "via_site": [("PAD", STR), ("mm", NUM)],
    "chain": [("FROM", STR), ("[REF, ...]", ORDERED), ("TO", STR), ("mm", NUM)],
    "crossings": [("NETS", NETS), ("limit", NUM)],
    "maxpath": [("PAD", STR), ("PAD", STR), ("mm", NUM)],
    "match": [("[(PAD, PAD), ...]", PAIRS), ("mm", NUM)],
    "skew": [("NET", STR), ("NET", STR), ("mm", NUM)],
    "ref": [("NETS", NETS), ("mm", NUM)],
    "current": [("PAD", STR), ("PAD", STR), ("amps", NUM)],
    "via_near": [("PAD", STR), ("mm", NUM)],
    "loop": [("CAP", STR), ("PIN", STR), ("mm", NUM)],
    "apart": [("QUIET", NETS), ("NOISY", NETS), ("mm", NUM)],
    "clear_under": [("REF", STR), ("mm", NUM)],
    "segments": [("NETS", NETS), ("excess", NUM)],
    "bends": [("NETS", NETS), ("[KIND, ...]", STRS)],
    "margin": [("NETS", NETS), ("mm", NUM)],
    "jogs": [("NETS", NETS), ("mm", NUM)],
}
_OPTIONAL = {"chain": 3}                    # entries may stop after this many fields
_VALUE = {"ground": NETS, "islands": NETS, "tidy": NETS, "via_in_pad": NETS,
          "via_gnd": NUM, "temp_rise": NUM, "fab": STR, "fab_copper_oz": NUM}
_DICT = {"maxlen": ("NET", "mm"), "coverage": ("LAYER", "share")}
_DICT_NONE = {"coverage"}                   # a layer at None is reported, not judged
_SEQ = (list, tuple, set, frozenset)
KEYS = sorted({*_ROW, *_VALUE, *_DICT})


def _is(v, t) -> bool:
    if t == NUM:
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == STR:
        return isinstance(v, str)
    if t == STRS:
        return isinstance(v, _SEQ) and all(isinstance(x, str) for x in v)
    if t == ORDERED:                        # chain's series: in order, so not a set
        return isinstance(v, (list, tuple)) and all(isinstance(x, str) for x in v)
    if t == NETS:
        return isinstance(v, str) or _is(v, STRS)
    if t == PAIRS:
        return isinstance(v, _SEQ) and all(
            isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(x, str) for x in p) for p in v)
    raise AssertionError(t)


def check(spec) -> dict:
    """The REVIEW its checks read, keys set to None or False left out; refuse
    (exit 64) one whose keys or shapes they cannot read."""
    if not isinstance(spec, dict):
        raise Usage(f"REVIEW is {type(spec).__name__}, not a dict of keys (see `boardwright review --help`)")
    for key, v in spec.items():
        if key not in KEYS:
            near = difflib.get_close_matches(str(key), KEYS, n=1)
            raise Usage(f"REVIEW: unknown key {key!r}" + (f"; did you mean {near[0]!r}?" if near else "")
                        + f" The keys are {', '.join(KEYS)}.")
        if v is None or v is False:
            continue
        if key in _VALUE:
            if not _is(v, _VALUE[key]):
                raise Usage(f"REVIEW {key}: {v!r} is not {_VALUE[key] if _VALUE[key] != NETS else 'a net, a pattern or a list of them'}")
            continue
        if key in _DICT:
            kl, vl = _DICT[key]
            if not isinstance(v, dict) or not all(
                    isinstance(k, str) and (_is(x, NUM) or (x is None and key in _DICT_NONE)) for k, x in v.items()):
                raise Usage(f"REVIEW {key}: {v!r} is not {{{kl}: {vl}, ...}}")
            continue
        row = _ROW[key]
        shape = "(" + ", ".join(lb for lb, _t in row[:_OPTIONAL.get(key, len(row))]) \
            + ("".join(f"[, {lb}]" for lb, _t in row[_OPTIONAL[key]:]) if key in _OPTIONAL else "") + ")"
        if not isinstance(v, _SEQ):
            raise Usage(f"REVIEW {key}: {v!r} is not a list of {shape}")
        for e in v:
            ok = (isinstance(e, (list, tuple)) and _OPTIONAL.get(key, len(row)) <= len(e) <= len(row)
                  and all(_is(x, t) for x, (_lb, t) in zip(e, row)))
            if not ok:
                raise Usage(f"REVIEW {key}: entry {e!r} is not {shape}")
            if key == "near" and any("." not in pad for pad in e[:2]):
                raise Usage(f"REVIEW near: entry {e!r} needs both pads in REF.PAD form")
    return {k: v for k, v in spec.items() if v is not None and v is not False}
