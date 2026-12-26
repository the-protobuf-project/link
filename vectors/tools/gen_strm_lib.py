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
from lk_out import flat  # noqa: E402
from gen_strm_sc import CAN_SEND, CH, IDENT, Msg, Sc  # noqa: E402,F401


def idle_with_end(steps):
    """True when a "tx -" step comes while an END is queued and no acknowledged message of channel 3 is in flight.

    That is a mistake in a case: an END that is queued while the position is free is returned by the next call for
    bytes (7.7), as a CANCEL is, so the case must expect that END and not "nothing".
    """
    held, ends = False, 0
    for s in steps:
        w = s.split(" ")
        if w[0] in ("down", "cancel") or s.startswith("got result"):
            held, ends = held and w[0] != "down", 0
        elif w[0] == "end" and w[-1] == "OK":
            ends += 1
        elif w[0] in ("tx", "rx") and w[1] != "-":
            b = bytes.fromhex(w[1])
            if w[0] == "tx" and b[0] >> 4 == 1 and b[0] & 2 and b[1] >> 4 == 3:
                held, ends = True, 0 if b[1] & 15 == 5 else ends
            elif w[0] == "rx" and b[0] == 0x20 and b[1] >> 4 == 3 and b[1] & 15 != 1:
                held = False
        elif s == "tx -" and ends and not held:
            return True
    return False


class SVec(NVec):
    """NVec that also counts the WOULD_BLOCK results of item, end and ritem, and RETRANSMITS by the timer only (spec 3.6)."""

    def case(self, name, ref, pair, steps, ignore=(), **counts):
        """NVec.case, after the check that no step says "nothing to send" while a queued END could be returned (7.7)."""
        steps = list(flat(steps))
        assert not idle_with_end(list(self.expand(steps))), "%s: tx - while an END is queued at a free position" % name
        super().case(name, ref, pair, steps, ignore, **counts)

    def resends(self, steps, pair):
        """RETRANSMITS (3.6): DATA packets taken again after a timer step in the same session.

        The same bytes in a later session are a new message, not a resend: every session numbers its messages again, so
        the REQUEST of a call after a loss has the bytes of the REQUEST before it. A loss, "down", "up" or "nonce" starts
        a new session with nothing seen. A resend after BUSY has a new seq and never matches.
        """
        if pair.stream:
            return 0
        n, seen, epoch = 0, {}, 0
        for s in self.expand(steps):
            w = s.split(" ")
            if w[0] in ("now", "clock"):
                epoch += 1
            elif w[0] in ("down", "up", "nonce", "close") or s.startswith("got event SESSION_LOST"):
                seen = {}
            elif w[0] == "tx" and w[1] != "-" and int(w[1][:2], 16) >> 4 == 1:
                n += w[1] in seen and seen[w[1]] < epoch
                seen[w[1]] = epoch
        return n

    def tally(self, steps, pair):
        """Counters of NVec, and WOULD_BLOCK for every send step of a stream message that ends with that result."""
        t = super().tally(steps, pair)
        t["RETRANSMITS"] = self.resends(steps, pair)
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
