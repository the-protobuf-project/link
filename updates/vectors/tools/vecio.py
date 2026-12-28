"""Shared by the checks of updates/vectors/tools: reading the vector files and recording differences."""
import os

VEC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERRORS = []


def unhex(s):
    """The bytes of a hex word; - is no bytes."""
    return b"" if s == "-" else bytes.fromhex(s)


def lines(name):
    """The lines of a vector file as (verb, case name or None, key=value pairs, words after the arrow)."""
    with open(os.path.join(VEC, name)) as f:
        for raw in f:
            raw = raw.strip()
            if not raw or raw.startswith("#") or raw.startswith("updatevec"):
                continue
            w = raw.split(" ")
            res = w[w.index("->") + 1:] if "->" in w else []
            w = w[: w.index("->")] if "->" in w else w
            nm = w[1] if len(w) > 1 and "=" not in w[1] else None
            kv = dict(x.split("=", 1) for x in w[2 if nm else 1:])
            yield w[0], nm, kv, res


def fail(msg):
    """Records a difference."""
    ERRORS.append(msg)
