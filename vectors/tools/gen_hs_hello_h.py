"""Handshake vectors, part h: an incompatible peer nonce is forgotten at every entry into state HELLO (spec 8.2 step 3) and the
nonce that Link uses for a restart (8.1: never 0, never the previous own nonce; previous + 1 then, 0 skipped)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import count  # noqa: E402,F401

INCOMPATIBLE = "INCOMPATIBLE_VERSION"


def forgotten(v):
    """8.2 step 3: once per nonce inside one state HELLO; after down and up, or after a loss, the same nonce is reported again."""
    p = L.pa("a")
    q = L.renew(p, L.NEW[0])
    h0, hq = p.hello_me(0, 0), q.hello_me(0, 0)
    inc, nb = L.hp(p, L.B0, 0, 0, ver=0x22), p.pr["nonce"]
    first = [L.up(p.nonce), p.tx(h0), "now 100", p.rx(inc), L.ev(INCOMPATIBLE), p.tx(h0), p.rx(inc), "tx -", "state HELLO"]
    v.case("hs_incompatible_reported_again_after_down_and_up", "8.2 step 3: a new state HELLO (down, up) forgets the "
           "incompatible nonce: reported and answered once again", p,
           [first, "now 200", "down", "state CLOSED", "tx -", "now 300", L.up(q.nonce), q.tx(hq), "now 400", q.rx(inc),
            L.ev(INCOMPATIBLE), q.tx(hq), q.rx(inc), "tx -", "deadline 800", "state HELLO"])
    v.case("hs_incompatible_reported_again_after_session_lost", "8.2 step 3: a new state HELLO after a loss forgets it too", p,
           [L.nonce(L.NEW[0]), first, "now 200", p.rx(p.hello_pr(0, p.nonce)), "state ESTABLISHED", p.tx(p.hello_me(1, nb)),
            L.setup_tx(p), "now 300", p.rx(L.CLOSE), L.lost("CLOSE_RECEIVED"), "state HELLO", q.tx(hq), "now 400", q.rx(inc),
            L.ev(INCOMPATIBLE), q.tx(hq), q.rx(inc), "tx -", "state HELLO"])


def restarts(v):
    """8.1: the nonce source gives 0, the previous own nonce, or FFFFFFFF + a bad value: previous + 1, 0 skipped (1)."""
    p = L.pa("a")
    n = L.NEW
    close = L.CLOSE
    nb = p.pr["nonce"]
    for name, given, want, ref in (
            ("zero", 0, p.nonce + 1, "the source gives 0: previous own nonce + 1"),
            ("same_as_previous", p.nonce, p.nonce + 1, "the source gives the previous own nonce: previous + 1"),
            ("same_as_peer", nb, p.nonce + 1, "the source gives the peer nonce last seen: previous own nonce + 1")):
        q = L.renew(p, want)
        v.case("hs_nonce_restart_" + name, "8.1, 8.2: " + ref, p,
               [L.nonce(given), v.run(p, "open"), "now 1000", p.rx(close), L.lost("CLOSE_RECEIVED"), "state HELLO", q.tx(q.hello_me(0, 0)),
                "tx -", "deadline 1500", L.reopen(q), "state OPEN"])
    q1, q2 = L.renew(p, n[0]), L.renew(p, n[0] + 1)
    v.case("hs_nonce_second_restart_same_as_previous", "8.1: the source gives the same good value twice: the second restart "
           "uses it + 1", p,
           [L.nonce(n[0]), L.nonce(n[0]), v.run(p, "open"), "now 1000", p.rx(close), L.lost("CLOSE_RECEIVED"), q1.tx(q1.hello_me(0, 0)),
            L.reopen(q1), "now 3000", q1.rx(close), L.lost("CLOSE_RECEIVED"), q2.tx(q2.hello_me(0, 0)), "tx -", "state HELLO"])
    top = L.pa("max", nonce=0xFFFFFFFF)
    one = L.renew(top, 1)
    for name, given in (("zero", 0), ("same_as_previous", 0xFFFFFFFF)):
        v.case("hs_nonce_restart_after_ffffffff_%s" % name, "8.1: previous own nonce FFFFFFFF, a bad value: previous + 1 is 0, "
               "which is skipped: 1", top,
               [L.nonce(given), v.run(top, "open"), "now 1000", top.rx(close), L.lost("CLOSE_RECEIVED"), "state HELLO",
                one.tx(one.hello_me(0, 0)), "tx -", L.reopen(one), "state OPEN"])
    nb = p.pr["nonce"]
    t = L.pa("p3", nonce=nb - 1)   # previous own nonce + 1 is the peer nonce: 1 is added again
    t2 = L.renew(t, nb + 1)
    v.case("hs_nonce_restart_previous_plus_1_is_peer_nonce", "8.1: previous own nonce + 1 is the peer nonce last seen: add 1 again",
           t, [L.nonce(0), v.run(t, "open"), "now 1000", t.rx(close), L.lost("CLOSE_RECEIVED"), "state HELLO",
               t2.tx(t2.hello_me(0, 0)), "tx -", L.reopen(t2), "state OPEN"])
    h0, r = p.hello_me(0, 0), L.renew(p, p.nonce + 1)
    v.case("hs_nonce_own_nonce_in_hello_zero", "8.1, 8.2 step 1: the nonce replaced in state HELLO: the source gives 0, the next HELLO has previous + 1", p,
           [L.nonce(0), L.up(p.nonce), p.tx(h0), p.rx(h0), count(BAD_HELLO=1), "tx -", "deadline 500", "now 500",
            r.tx(r.hello_me(0, 0)), "deadline 1500", "state HELLO"])


def pending(v):
    """8.2: a HELLO that only the stray rule asked for leaves the repeat timer and its deadline as they are (also while pending)."""
    p = L.pa("a")
    h0, stray = p.hello_me(0, 0), L.P.data(1, L.P.PUBLISH, 0, L.PUB + b"\x01", True)
    v.case("hs_stray_hello_leaves_repeat_deadline", "8.2, 6.5: a stray at 300 makes a HELLO pending: the deadline stays 600, "
           "before and after its tx", p,
           [L.up(p.nonce), "now 100", p.tx(h0), "deadline 600", "now 300", p.rx(stray), count(NOT_ESTABLISHED=1), "deadline 600",
            p.tx(h0), "tx -", "deadline 600", "now 599", "tx -", "now 600", p.tx(h0), "tx -", "deadline 1600", "state HELLO"])


def held_peer_nonce(v):
    """8.1: the peer nonce 'last seen' is the one the core holds: a new state HELLO holds none, so the old one is no reason to correct."""
    p = L.pa("a")
    nb = p.pr["nonce"]
    q, r = L.renew(p, L.NEW[0]), L.renew(p, nb)
    v.case("hs_nonce_replaced_in_hello_old_peer_nonce_used", "8.1, 8.2 step 1: after a loss the state HELLO holds no peer nonce: "
           "the source gives the old one and it is used", p,
           [L.nonce(L.NEW[0]), L.nonce(nb), v.run(p, "open"), "now 1000", p.rx(L.CLOSE), L.lost("CLOSE_RECEIVED"),
            "state HELLO", q.tx(q.hello_me(0, 0)), q.rx(q.hello_me(0, 0)), count(BAD_HELLO=1), "tx -", "deadline 1500",
            "now 1500", r.tx(r.hello_me(0, 0)), "deadline 2500", "state HELLO"])


def extra(v):
    """All cases of this part."""
    for f in (forgotten, restarts, pending, held_peer_nonce):
        f(v)
