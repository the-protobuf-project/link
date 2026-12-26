"""Handshake vectors, part b: reply rule, stray rule, own nonce, the 100 ms limits (spec 8.2, 8.3, 3.5)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, count  # noqa: E402

DATA1 = P.data(1, P.PUBLISH, 0, L.PUB + b"\x01", True)
STRAYS = [("data", DATA1), ("data_best_effort", P.data(1, P.PUBLISH, 0, L.PUB + b"\x01")),
          ("data_channel0", P.data(0, P.PING, 0, b"", True)),
          ("data_absent_channel", P.data(9, P.PUBLISH, 0, L.PUB + b"\x01", True)),
          ("ack", P.ack_final(1, 0, 0)), ("progress_ack", P.ack_progress(1, 0, 14))]


def reply(v):
    """Reply rule in state HELLO: E = 0 or an echo that is not mine; no limit; the nonce of a later HELLO wins."""
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    r = p.hello_me(0, nb)
    v.case("hs_reply_in_hello_unlimited", "8.2: in HELLO every HELLO that is not an echo of my nonce is answered", p,
           [L.up(na), p.tx(p.hello_me(0, 0)), p.rx(p.hello_pr(0, 0)), p.tx(r), p.rx(p.hello_pr(0, 0)), p.tx(r),
            "now 10", p.rx(p.hello_pr(1, 0)), p.tx(r), p.rx(p.hello_pr(0, 0x77777777)), p.tx(r), "tx -",
            "state HELLO"])
    v.case("hs_hello_state_overwrites_peer_nonce", "8.2 step 3: a HELLO with another nonce overwrites peer_nonce", p,
           [L.up(na), p.tx(p.hello_me(0, 0)), p.rx(L.hp(p, L.B0, 0, 0)), p.tx(p.hello_me(0, L.B0)),
            p.rx(p.hello_pr(0, 0)), p.tx(r), "tx -", "state HELLO"])


def stray(v):
    """Stray rule: DATA or ACK in HELLO is dropped (NOT_ESTABLISHED) and a HELLO is sent, one per 100 ms."""
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    h0, r = p.hello_me(0, 0), p.hello_me(0, nb)
    for name, pkt in STRAYS:
        v.case("hs_stray_" + name, "3.5 step 6, 8.2: dropped (NOT_ESTABLISHED) and a HELLO at once", p,
               [L.up(na), p.tx(h0), p.rx(pkt), count(NOT_ESTABLISHED=1), p.tx(h0), "tx -", "state HELLO"])
    v.case("hs_stray_hello_echoes_known_peer", "8.2: the stray HELLO carries the peer nonce when it is known", p,
           [L.up(na), p.tx(h0), p.rx(p.hello_pr(0, 0)), p.tx(r), p.rx(DATA1), count(NOT_ESTABLISHED=1), p.tx(r),
            "tx -"])
    steps = [L.up(na), p.tx(h0)]
    for t in (0, 99, 100, 199, 200):
        steps += (["now %d" % t] if t else []) + [p.rx(DATA1)] + ([p.tx(h0)] if t in (0, 100, 200) else []) + ["tx -"]
    v.case("hs_stray_limit_100ms", "6.5, 8.2: a stray HELLO 100 ms after the last stray one: yes; 99 ms: no; "
           "schedule untouched", p,
           steps + [count(NOT_ESTABLISHED=5), "deadline 500", "state HELLO"])
    v.case("hs_stray_limit_counts_stray_sends_only", "6.5: a timer-driven HELLO does not use up the stray limit", p,
           [L.up(na), p.tx(h0), "now 500", p.tx(h0), p.rx(DATA1), p.tx(h0), "now 599", p.rx(DATA1), "tx -",
            "now 600", p.rx(DATA1), p.tx(h0), "tx -", count(NOT_ESTABLISHED=3), "deadline 1500", "state HELLO"])
    v.case("hs_stray_not_after_parse_failure", "3.5 step 5: a packet that fails parsing never causes a stray HELLO", p,
           [L.up(na), p.tx(h0), p.rx(bytes([0x10, 0x10])), p.rx(bytes([0x14, 0x10, 0, 0x20, 1])),
            count(TRUNCATED=1, RESERVED_FLAG=1, NOT_ESTABLISHED=0), "tx -", "state HELLO"])
    v.case("hs_hello_in_closed", "8.3: a valid HELLO in CLOSED is dropped (NOT_ESTABLISHED), nothing is sent", p,
           [p.rx(p.hello_pr(0, 0)), count(NOT_ESTABLISHED=1), "tx -", "state CLOSED"])


def own_nonce(v):
    """Own nonce (8.2 step 1) in HELLO (nonce replaced, nothing sent), ESTABLISHED and OPEN (restart test not run)."""
    p = L.pa("a")
    na, q = p.nonce, L.renew(p, L.NEW[0])
    h0 = p.hello_me(0, 0)
    base = [L.up(na), p.tx(h0), L.nonce(L.NEW[0])]
    tail = [count(BAD_HELLO=1), "tx -", "deadline 500", "state HELLO", "now 500", q.tx(q.hello_me(0, 0)),
            "deadline 1500"]
    v.case("hs_own_nonce_in_hello", "8.2 step 1: dropped, nonce replaced, nothing sent; the new one rides the next "
           "timer HELLO", p, [base, p.rx(p.hello_me(0, 0)), tail])
    v.case("hs_own_nonce_in_hello_echoing_me", "8.2 step 1 comes before step 3: no ESTABLISHED", p,
           [base, p.rx(p.hello_me(1, na)), tail])
    for st, name in (("estab", "ESTABLISHED"), ("open", "OPEN")):
        v.case("hs_own_nonce_in_%s_before_restart_test" % st, "8.2 step 1: a HELLO of my nonce that echoes my nonce is "
               "dropped, not a restart", p,
               [v.run(p, st), p.rx(p.hello_me(1, na)), count(BAD_HELLO=1), "tx -", "state " + name])
    v.case("hs_own_nonce_reflected_in_open", "8.2 step 1: a reflected HELLO is dropped, nothing is sent", p,
           [v.run(p, "open"), "now 500", p.rx(p.hello_me(1, p.pr["nonce"])), count(BAD_HELLO=1), "tx -", "state OPEN"])


def limits(v):
    """The 100 ms limit of a session: one HELLO per 100 ms for the reply rule and step 2(b), from the last one taken."""
    p = L.pa("a")
    nb, na = p.pr["nonce"], p.nonce
    old, h1 = L.hp(p, L.B0, 0, 0), p.hello_me(1, nb)
    v.case("hs_session_limit_step_2b", "6.5, 8.2: a stale HELLO is answered only 100 ms (not 99) after my last HELLO; "
           "a flood costs one per 100 ms", p,
           [v.run(p, "open"), "now 99", p.rx(old), "tx -", "now 100", p.rx(old), p.tx(h1), "tx -", "now 150",
            p.rx(old), "tx -", "now 199", p.rx(old), "tx -", "now 200", p.rx(old), p.tx(h1), "tx -", "state OPEN"])
    v.case("hs_session_limit_shared_with_reply_rule", "8.2: the reply rule and step 2(b) share the limit", p,
           [v.run(p, "open"), "now 100", p.rx(old), p.tx(h1), "now 150", p.rx(p.hello_pr(0, na)), "tx -",
            "now 200", p.rx(p.hello_pr(0, na)), p.tx(h1), "tx -", p.rx(p.hello_pr(1, na)), "tx -", "state OPEN"])
    v.case("hs_session_e1_echo_no_reply", "8.2 step 5: E = 1 and my nonce echoed: nothing is sent, however late", p,
           [v.run(p, "open"), "now 5000", p.rx(p.hello_pr(1, na)), "tx -", "state OPEN"])


def rules(v):
    """All cases of this part."""
    for f in (reply, stray, own_nonce, limits):
        f(v)
