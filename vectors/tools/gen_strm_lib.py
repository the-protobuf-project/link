"""Shared helpers of the gen_strm*.py generators: SVec, the link pairs, payloads and main."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

import lk_pkt as P  # noqa: E402,F401
import lk_strm as S  # noqa: E402
from gen_call_lib import main  # noqa: E402,F401
from gen_rel_vec import NVec  # noqa: E402
from gen_strm_sc import CAN_SEND, CH, IDENT, Msg, Sc  # noqa: E402,F401


class SVec(NVec):
    """NVec that also counts the WOULD_BLOCK results of item, end and ritem (spec 3.6)."""

    def tally(self, steps, pair):
        """Counters of NVec, and WOULD_BLOCK for every send step of a stream message that ends with that result."""
        t = super().tally(steps, pair)
        t["WOULD_BLOCK"] += sum(1 for s in self.expand(steps) if s.split(" ")[0] in ("item", "end", "ritem")
                                and s.endswith("-> WOULD_BLOCK"))
        return t


def caller(sw=2, psw=2, **kw):
    """Link A as the caller; own stream_window sw, the peer's psw; kw are link keys."""
    return S.SPair("A", sw, psw, **kw)


def callee(sw=2, psw=2, **kw):
    """Link B as the callee; own stream_window sw, the peer's psw; kw are link keys."""
    return S.SPair("B", sw, psw, **kw)


def pay(i, n=1):
    """A payload of n bytes that names the item: i, i + 1, ... mod 256 (so no two items of a stream are alike)."""
    return bytes((i + k) % 256 for k in range(n))
