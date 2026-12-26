"""Security vectors: X8, a server-stream call, inside a protected session (spec 3.7, 7.7, 10, X8): entry-built messages are sealed."""

import lk_pkt as P
from gen_sec_lib import flow, noprot
from gen_strm_lib import Msg, Sc
from lk_seal_pair import SPair
from lk_strm import ROLE_W, caps

A1, A2, A3 = b"\xA1", b"\xA2", b"\xA3"


class XPair(SPair):
    """A required link (role A or B) with the stream windows of X8: A 2, B 1; the SECURE bit and W are in HELLO byte 15."""

    def __init__(self, role):
        """The link under test has the window of its role, the peer that of the other role; the macros are named x8<role>."""
        other = "B" if role == "A" else "A"
        super().__init__("x8" + role.lower(), role=role, peer=dict(stream_window=ROLE_W[other]))
        self.cfg["stream_window"] = ROLE_W[role]

    def link(self):
        """The lines of SPair with the key stream_window (own W) before the line of the security keys."""
        lines = super().link()
        return lines[:-1] + ["link stream_window=%d" % self.cfg["stream_window"]] + lines[-1:]

    def hello_me(self, e=0, echo=0, **kw):
        """A HELLO of the link under test: bit 0 RELIABLE, bit 1 SECURE and the stream_window in bits 7-4."""
        kw.setdefault("caps", caps(1, self.cfg["stream_window"]) | 2)
        return super().hello_me(e, echo, **kw)

    def hello_pr(self, e=0, echo=0, **kw):
        """A HELLO of the peer: the same bits with its own stream_window."""
        kw.setdefault("caps", caps(1, self.pr["stream_window"]) | 2)
        return super().hello_pr(e, echo, **kw)


class SealedSc(Sc):
    """Sc whose packets travel inside SEALED packets: every tx and rx takes the next counter of its direction (3.7)."""

    def __init__(self, v, p):
        """The script of one call on the link p, after the handshake (counters 2 and 2); inner packets of 223 bytes at most."""
        super().__init__(v, p, size=p.size() - 21)
        self.f = flow(p)

    def tx(self, *xs):
        """Steps: the link returns these messages or packets, each sealed with the next counter when it is taken."""
        for x in xs:
            self.o([self.f.tx(k) for k in (x.pkts if isinstance(x, Msg) else [x])])
        return xs[0] if len(xs) == 1 else None

    def rx(self, *xs):
        """Steps: these messages or packets of the peer arrive, each sealed with the next counter of the peer."""
        for x in xs:
            self.o([self.f.rx(k) for k in (x.pkts if isinstance(x, Msg) else [x])])
        return xs[0] if len(xs) == 1 else None


def x8(v):
    """X8 in a protected session, A and B as the link under test: RITEMs, the RGRANT built from the entry, the REPLY, all sealed."""
    ref = "X8, 3.7, 7.7: server stream, A W=2, B W=1, sealed: "
    a = SealedSc(v, XPair("A"))
    a.open(b"\x01")
    a.get(A1)
    a.get(A2)
    a.o("tx -")
    a.consume(1)
    a.grant_out()
    a.get(A3)
    a.reply_in()
    a.consume(2, "NOT_FOUND")
    a.o("tx -", noprot(), "state OPEN")
    v.case("x8_sealed_caller", ref + "A as the link under test; its RGRANT is sealed when taken", a.p, a.steps)
    b = SealedSc(v, XPair("B"))
    b.open(b"\x01")
    b.acked(b.put(A1))
    b.acked(b.put(A2))
    b.put(A3, "WOULD_BLOCK")
    b.grant_in(3)
    b.acked(b.put(A3))
    b.reply_out()
    b.o("tx -", noprot(), "state OPEN")
    v.case("x8_sealed_callee", ref + "B as the link under test; the RGRANT of the peer arrives sealed", b.p, b.steps)
