"""Handshake vectors, part f: HELLO after a silence of 2^31 ms or more (spec 13, 1, 6.5, 8.2)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from lk_jumps import JUMPS  # noqa: E402



def restart_answered(v):
    """13, 8.2 step 2(b), 6.5: a restarted peer's HELLO (new nonce, echo 0) after the jump is answered: the last HELLO was taken
    long ago (at 0, or at 5000), so the 100 ms limit is no obstacle; the limit works again from the answer on."""
    p = L.pa("a")
    nb = p.pr["nonce"]
    restart, h1 = L.hp(p, L.B2, 0, 0), p.hello_me(1, nb)
    for tag, j, text in JUMPS:
        ref = "13, 8.2 step 2(b): after %s a restarted peer's HELLO is answered; " % text
        v.case("hs_jump_%s_restart_hello_answered" % tag, ref + "100 ms limit works", p,
               [v.run(p, "open"), "now %d" % j, p.rx(restart), p.tx(h1), "tx -", "now %d" % (j + 99), p.rx(restart), "tx -",
                "now %d" % (j + 100), p.rx(restart), p.tx(h1), "tx -", "state OPEN"])
        v.case("hs_jump_%s_restart_hello_answered_taken_at_5000" % tag, ref + "last HELLO taken at 5000", p,
               [v.run(p, "open"), "now 5000", p.rx(restart), p.tx(h1), "tx -", "now %d" % (5000 + j), p.rx(restart), p.tx(h1),
                "tx -", "now %d" % (5000 + j + 99), p.rx(restart), "tx -", "state OPEN"])


def hello_repeat(v):
    """13, 8.2, 6.5: a link in HELLO takes its HELLO at the first step after the jump (every running timer is due), once; the
    next repeat counts from that moment (1000 ms after the first repeat, 4000 ms at the cap)."""
    p = L.pa("a")
    h0 = p.hello_me(0, 0)
    for tag, j, _ in JUMPS:
        v.case("hs_jump_%s_hello_repeat_first_step" % tag, "13, 8.2, 6.5: HELLO at the first step after the jump, next in 1000 ms", p,
               [L.up(p.nonce), p.tx(h0), "deadline 500", "now %d" % j, p.tx(h0), "tx -", "deadline %d" % (j + 1000),
                "now %d" % (j + 999), "tx -", "now %d" % (j + 1000), p.tx(h0), "tx -", "deadline %d" % (j + 3000), "state HELLO"])
    for tag, j, _ in JUMPS[1:]:
        steps = [L.up(p.nonce), p.tx(h0)]
        for t in (500, 1500, 3500, 7500):
            steps += ["now %d" % t, p.tx(h0)]
        v.case("hs_jump_%s_hello_repeat_at_cap" % tag, "13, 8.2, 6.5: at the 4000 ms cap: HELLO after the jump, next in 4000 ms", p,
               steps + ["deadline 11500", "now %d" % j, p.tx(h0), "tx -", "deadline %d" % (j + 4000), "state HELLO"])


def extra(v):
    """All cases of this part."""
    for f in (restart_answered, hello_repeat):
        f(v)
