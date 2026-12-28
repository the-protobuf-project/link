"""The standard handshake of spec 10.3 as steps, and Flow: sealed packets with the counters of both directions.

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

import lk_pkt as P
from lk_seal import SECURE, seal, secure
from lk_wire import hx


def note(way, counter, inner):
    """A comment line for a sealed tx or rx: the counter and the inner packet (docs/vectors.md, Protected sessions)."""
    return "# %s counter %d, inner %s" % (way, counter, hx(inner))


class Flow:
    """Sealed packets of one session of pair p, with the next counter of each direction (ct: sent, cr: received)."""

    def __init__(self, p, ct=0, cr=0, run=None):
        """The counters start at ct and cr (2 and 2 after the handshake of 10.10)."""
        self.p, self.run, self.ct, self.cr = p, run or p.run(), ct, cr
        r = self.run
        self.k_tx, self.k_rx = (r.k_i2r, r.k_r2i) if p.init else (r.k_r2i, r.k_i2r)

    def tx(self, inner, c=None, lead=False):
        """Steps: the link returns the inner packet sealed with counter c (default: the next one)."""
        c = self.ct if c is None else c
        self.ct = c + 1
        return [note("tx", c, inner), self.p.tx(seal(self.k_tx, c, inner), lead)]

    def rx(self, inner, c=None):
        """Steps: the peer's inner packet arrives sealed with counter c (default: the next one)."""
        c = self.cr if c is None else c
        self.cr = c + 1
        return [note("rx", c, inner), self.p.rx(seal(self.k_rx, c, inner))]

    def raw(self, inner, c):
        """The SEALED bytes of the peer for this inner packet and counter (no step, the counters stay)."""
        return seal(self.k_rx, c, inner)

    def ack_after_first(self, window, parts):
        """True when the receiver of a SECURE message in two fragments sends a progress ACK after the first (6.2).

        Progress ACKs must be in use (4.2) and the receiver's own frag_window must be 1 or 2: one is sent after every
        ceil(window / 2) accepted fragments, never for the fragment that completes the message. A SECURE message is 53
        bytes, so a usable size of 41 or more gives at most two fragments."""
        assert parts <= 2, "a SECURE message has at most two fragments"
        return parts == 2 and self.p.progress and (window + 1) // 2 == 1

    def secure_tx(self, seq, payload):
        """Steps: the link sends a plain SECURE message (cut for the packet size; the peer's progress ACK when 6.2 asks for it)."""
        pk = P.split(0, SECURE, seq, b"", payload, self.p.size(), True)
        out = [self.p.tx(x) for x in pk]
        if self.ack_after_first(self.p.pr["frag_window"], len(pk)):
            out.append(self.p.rx(P.ack_progress(0, seq, len(pk[0]) - 5)))
        return out

    def secure_rx(self, seq, payload):
        """Steps: the peer sends a plain SECURE message; the link's progress ACK follows the first fragment when 6.2 asks for it."""
        pk = P.split(0, SECURE, seq, b"", payload, self.p.size(), True)
        out = []
        for i, x in enumerate(pk):
            out.append(self.p.rx(x))
            if i == 0 and self.ack_after_first(self.p.cfg["frag_window"], len(pk)):
                out.append(self.p.tx(P.ack_progress(0, seq, len(pk[0]) - 5)))
        return out

    def setup(self, side, seq=1):
        """The sealed-size packets of a SETUP (seq 1, or the one a BUSY resend moved) of side 'me' or 'pr'."""
        return P.split(0, P.SETUP, seq, b"", self.p.setup_payload(side), self.p.size() - 21, True)


def stages(p, second):
    """The cumulative steps (hello, estab, keyed, ready, open) of the standard handshake with link p under test."""
    f, me, pr = Flow(p), p.nonce, p.pr["nonce"]
    ack = [p.tx(P.ack_final(0, 0, 0))]
    ups = ["ephemeral " + hx(p.e_lut), "up %08X" % me]
    diff = ["got event SECURITY_DIFFERS"] if p.mode == "required" and not p.pr["secure"] else []
    s = {}
    if second:
        s["hello"] = ups + [p.rx(p.hello_pr(0, 0)), p.tx(p.hello_me(0, pr), p.stream), "state HELLO"]
        s["estab"] = s["hello"] + [p.rx(p.hello_pr(1, me)), diff, "state ESTABLISHED", p.tx(p.hello_me(1, pr))]
    else:
        s["hello"] = ups + [p.tx(p.hello_me(0, 0), p.stream), "state HELLO"]
        s["estab"] = s["hello"] + [p.rx(p.hello_pr(0, me)), diff, "state ESTABLISHED",
                                   p.tx(p.hello_me(1, pr)), p.rx(p.hello_pr(1, me))]
    m1, m2 = f.run.payload(1), f.run.payload(2)
    if p.init:
        s["estab"] += f.secure_tx(0, m1)
        s["keyed"] = s["estab"] + [p.rx(P.ack_final(0, 0, 0))] + f.secure_rx(0, m2) + ack
    else:
        s["keyed"] = s["estab"] + f.secure_rx(0, m1) + ack + f.secure_tx(0, m2) + [p.rx(P.ack_final(0, 0, 0))]
    s["estab"] = s["estab"] + ["state ESTABLISHED"]
    s["keyed"] = s["keyed"] + [f.tx(x) for x in f.setup("me")] + ["state ESTABLISHED"]
    s["ready"] = s["keyed"] + [f.rx(x) for x in f.setup("pr")] + [f.tx(P.ack_final(0, 0, 1)), "state ESTABLISHED"]
    s["open"] = s["ready"] + [f.rx(P.ack_final(0, 0, 1)), "got event OPEN arg=%d" % p.m(), "state OPEN"]
    return s
