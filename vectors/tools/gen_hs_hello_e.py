"""Handshake vectors, part e: own nonce and the 100 ms limit, the echo after a loss, a wrong ESTABLISHED not corrected."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, count  # noqa: E402

DATA1 = P.data(1, P.PUBLISH, 0, L.PUB + b"\x01", True)


def own_nonce_limit(v):
    """8.2 step 1: a HELLO with my nonce sends nothing at 99 or at 100 ms and does not touch the session limit."""
    p = L.pa("a")
    nb = p.pr["nonce"]
    own, old, h1 = p.hello_me(1, nb), L.hp(p, L.B0, 0, 0), p.hello_me(1, nb)
    v.case("hs_own_nonce_sends_nothing_at_99_and_100", "8.2 step 1, 6.5: no HELLO at 99 ms or 100 ms; the stale HELLO at 100 ms "
           "is answered", p,
           [v.run(p, "open"), "now 99", p.rx(own), "tx -", "now 100", p.rx(own), "tx -", count(BAD_HELLO=2),
            p.rx(old), p.tx(h1), "tx -", "state OPEN"])


def echo_after_loss(v):
    """8.2, 8.7: every entry into HELLO sets peer_nonce to unknown: the next HELLOs echo 0 until a peer HELLO comes."""
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    q = L.renew(p, L.NEW[0])
    close = P.data(0, P.CLOSE, 0, b"\x00")
    v.case("hs_echo_zero_after_loss", "8.2, 8.7: after CLOSE_RECEIVED the HELLOs echo 0, not the old peer nonce; "
           "a peer HELLO sets it", p,
           [L.nonce(L.NEW[0]), v.run(p, "open"), "now 1000", p.rx(close), L.lost("CLOSE_RECEIVED"), q.tx(q.hello_me(0, 0)),
            q.rx(DATA1), count(NOT_ESTABLISHED=1), q.tx(q.hello_me(0, 0)), "tx -", "now 1100", q.rx(q.hello_pr(0, 0)),
            q.tx(q.hello_me(0, nb)), "tx -", "state HELLO", count(SESSIONS_LOST=1, SESSIONS_OPENED=1)])
    r = L.renew(L.peer(p, L.B2), L.NEW[0])
    v.case("hs_echo_after_peer_restart_is_the_new_peer", "8.2 step 2(a), step 3: PEER_RESTART: the HELLO that follows "
           "echoes the restarted peer (recorded by step 3), not 0", p,
           [L.nonce(L.NEW[0]), v.run(p, "open"), "now 1000", p.rx(L.hp(p, L.B2, 0, na)), L.lost("PEER_RESTART"),
            r.tx(r.hello_me(0, L.B2)), "tx -", "state HELLO"])


def correction_lost(v):
    """15, 8.2 step 3: a stale HELLO establishes wrongly and nothing corrects it: own SETUP unacknowledged, no completion."""
    p = L.pa("a")
    na = p.nonce
    q0, r = L.renew(L.peer(p, L.B0), na), L.renew(p, L.NEW[0])
    steps = [L.nonce(L.NEW[0]), L.up(na), p.tx(p.hello_me(0, 0)), p.rx(L.hp(p, L.B0, 0, na)), "state ESTABLISHED",
             q0.tx(q0.hello_me(1, L.B0)), L.setup_tx(q0)]
    for t in (2000, 6000):
        steps += ["now %d" % (t - 1), "tx -", "now %d" % t, L.setup_tx(q0), "tx -"]
    v.case("hs_stale_hello_correction_lost", "15, 8.2 step 3: the correcting HELLO is lost: SETUP resent twice, "
           "SETUP_TIMEOUT at 10000, no completion", p,
           steps + ["now 9999", "tx -", "state ESTABLISHED", "now 10000", L.lost("SETUP_TIMEOUT"), "state HELLO",
                    r.tx(r.hello_me(0, 0)), "tx -", "deadline 10500",
                    count(SESSIONS_LOST=1, SESSIONS_OPENED=0, RETRANSMITS=2)])


def stray_first(v):
    """6.5, 8.2: the first stray-caused HELLO of a state HELLO is sent at once, whatever other HELLOs were taken before it."""
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    h0, r = p.hello_me(0, 0), p.hello_me(0, nb)
    ref = "6.5, 8.2: first stray-caused HELLO of a state HELLO is at once: "
    v.case("hs_stray_first_at_once_after_reply_hello", ref + "20 ms after a reply-rule HELLO", p,
           [L.up(na), p.tx(h0), "now 40", p.rx(p.hello_pr(0, 0)), p.tx(r), "now 60", p.rx(DATA1), p.tx(r), "tx -",
            "now 100", p.rx(DATA1), "tx -", "now 159", p.rx(DATA1), "tx -", "now 160", p.rx(DATA1), p.tx(r), "tx -",
            count(NOT_ESTABLISHED=4), "state HELLO"])
    v.case("hs_stray_first_at_once_before_timer_hello", ref + "49 ms in, the timer HELLO at 500 is not delayed", p,
           [L.up(na), p.tx(h0), "now 49", p.rx(DATA1), p.tx(h0), "tx -", "now 499", "tx -", "now 500", p.tx(h0), "tx -",
            "deadline 1500", count(NOT_ESTABLISHED=1), "state HELLO"])
    q = L.renew(p, L.NEW[0])
    s = p.hs("open")
    steps = s[:3] + [p.rx(DATA1), p.tx(h0)] + s[3:]
    v.case("hs_stray_first_at_once_in_new_hello_state", ref + "the state HELLO after CLOSE_RECEIVED counts afresh", p,
           [L.nonce(L.NEW[0]), steps, "now 50", p.rx(L.CLOSE), L.lost("CLOSE_RECEIVED"), q.tx(q.hello_me(0, 0)),
            "now 60", q.rx(DATA1), q.tx(q.hello_me(0, 0)), "now 100", q.rx(DATA1), "tx -", "now 160", q.rx(DATA1),
            q.tx(q.hello_me(0, 0)), "tx -", "state HELLO", count(NOT_ESTABLISHED=4, SESSIONS_LOST=1, SESSIONS_OPENED=1)])


def extra(v):
    """All cases of this part."""
    for f in (own_nonce_limit, echo_after_loss, correction_lost, stray_first):
        f(v)
