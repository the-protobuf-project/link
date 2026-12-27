"""Security vectors: the replay window of spec 3.7 (RFC 4303 3.4.3): duplicate, c = hi, hi - 64, hi - 65, reorder, a jump."""

from gen_sec_lib import flow, go, got_pub, la, noprot, pub
from lk_out import count
from lk_seal import flip


class Window:
    """Steps that feed a link in OPEN with counters of the peer: accepted ones deliver a PUBLISH, refused ones do not.

    A model of the rule of 3.7 (hi and a 64-bit map, bit k for counter hi - 1 - k) checks every label."""

    def __init__(self, p):
        """p is the link under test (already OPEN, the peer has used counters 0 and 1)."""
        self.f, self.k, self.p, self.hi, self.map = flow(p), 0, p, 1, 1

    def accepts(self, c):
        """True when 3.7 accepts counter c now."""
        return c > self.hi or (self.hi - 64 <= c < self.hi and not self.map >> (self.hi - 1 - c) & 1)

    def mark(self, c):
        """Mark counter c as seen (3.7: marking)."""
        if c > self.hi:
            s = c - self.hi
            self.map, self.hi = ((self.map << s) | (1 << (s - 1))) & (2**64 - 1), c
        else:
            self.map |= 1 << (self.hi - 1 - c)

    def ok(self, c):
        """Steps: counter c is accepted (a best-effort PUBLISH with the next seq is delivered)."""
        assert self.accepts(c), "model refuses %d" % c
        self.mark(c)
        self.k += 1
        return self.f.rx(pub(self.k, bytes([self.k])), c) + [got_pub(bytes([self.k]))]

    def no(self, c):
        """Steps: counter c is REPLAY (a good packet, nothing is delivered or sent)."""
        assert not self.accepts(c), "model accepts %d" % c
        self.k += 1
        return self.f.rx(pub(self.k, bytes([self.k])), c) + ["tx -"]


def window(v):
    """c = hi, hi - 64 accepted, hi - 65 refused, a marked bit, reorder inside the window, a jump of more than 64."""
    p = la("ra")
    w = Window(p)
    v.case("replay_window_edges", "3.7: hi = 100: c = hi refused, 36 (hi - 64) accepted, 35 (hi - 65) refused, 36 again refused", p,
           [go(v, p, "open"), w.ok(100), w.no(100), w.ok(36), w.no(35), w.no(36), w.no(0), w.no(1), noprot(REPLAY=5)])
    w = Window(p)
    v.case("replay_window_reorder_and_shift", "3.7: reorder below hi accepted once; the bit of the old hi is set when hi moves", p,
           [go(v, p, "open"), w.ok(3), w.ok(2), w.no(2), w.no(3), w.ok(5), w.ok(4), w.no(3), w.no(5), w.no(4), w.ok(6),
            w.no(0), w.no(1), noprot(REPLAY=7)])
    w = Window(p)
    v.case("replay_window_shift_by_one_after_edge", "3.7: hi 100 to 101: 100 marked, 37 is the new edge, 36 is below it", p,
           [go(v, p, "open"), w.ok(100), w.ok(36), w.ok(99), w.ok(101), w.no(100), w.no(99), w.no(36), w.ok(37), w.no(37),
            noprot(REPLAY=4)])
    w = Window(p)
    v.case("replay_window_jump_over_64", "3.7: a jump above hi + 64 clears the map: the old counters are below the window", p,
           [go(v, p, "open"), w.ok(100), w.ok(99), w.ok(250), w.no(185), w.ok(186), w.no(100), w.no(99), w.no(250),
            noprot(REPLAY=4)])
    w = Window(p)
    v.case("replay_window_jump_of_exactly_64", "3.7: hi 1 to 65: counter 1 stays marked (bit 63), 0 is below the window", p,
           [go(v, p, "open"), w.ok(65), w.no(1), w.no(0), w.no(65), w.ok(2), w.ok(64), noprot(REPLAY=3)])
    w = Window(p)
    v.case("replay_bad_tag_leaves_the_window_alone", "3.7 check 7: AUTH moves nothing: after c = 1000 failed, c = 3 is accepted", p,
           [go(v, p, "open"), p.rx(flip(w.f.raw(pub(9), 1000), -1)), "tx -", w.ok(3), w.no(3), w.ok(1000), w.no(3),
            noprot(AUTH=1, REPLAY=2)])
