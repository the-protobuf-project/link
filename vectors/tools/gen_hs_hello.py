"""Generator of vectors/handshake.linkvec: spec 8.1 to 8.4 and 15 (order of HELLOs, schedule, rules)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_dflt_hs  # noqa: E402
import gen_hs_hello_b  # noqa: E402
import gen_hs_hello_c  # noqa: E402
import gen_hs_hello_d  # noqa: E402
import gen_hs_hello_e  # noqa: E402
import gen_hs_hello_f  # noqa: E402
import gen_hs_hello_g  # noqa: E402
import gen_hs_hello_h  # noqa: E402
import gen_hs_lib as L  # noqa: E402


def order(v):
    """A first, B first (the second to take a HELLO), both at once; each role is the link under test."""
    for r, mk in (("a", L.pa), ("b", L.pb)):
        p = mk(r)
        na, nb = p.nonce, p.pr["nonce"]
        h1 = p.hello_me(1, nb)
        v.case("hs_%s_first" % r, "8.2, 15, X3: my HELLO is taken before the peer's arrives; four HELLOs in all", p,
               [L.up(na), p.tx(p.hello_me(0, 0)), "state HELLO", p.rx(p.hello_pr(0, na)), "state ESTABLISHED",
                p.tx(h1), p.rx(p.hello_pr(1, na)), L.setup_tx(p), "tx -", "state ESTABLISHED"])
        v.case("hs_%s_second" % r, "8.2, 15, X3: the peer's HELLO arrives first; the reply is my first HELLO", p,
               [L.up(na), p.rx(p.hello_pr(0, 0)), "state HELLO", p.tx(p.hello_me(0, nb)), "tx -",
                p.rx(p.hello_pr(1, na)), "state ESTABLISHED", p.tx(h1), L.setup_tx(p), "tx -"])
        v.case("hs_%s_both_at_once" % r, "15 Simultaneous HELLO: three HELLOs of mine, six in all", p,
               [L.up(na), p.tx(p.hello_me(0, 0)), p.rx(p.hello_pr(0, 0)), "state HELLO", p.tx(p.hello_me(0, nb)),
                "tx -", p.rx(p.hello_pr(0, na)), "state ESTABLISHED", p.tx(h1), p.rx(p.hello_pr(1, na)),
                L.setup_tx(p), "tx -"])
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    v.case("hs_entering_established_always_sends_hello", "8.2: one HELLO (E = 1) on entering ESTABLISHED, "
           "whatever the E of the HELLO, and without the 100 ms limit", p,
           [L.up(na), p.tx(p.hello_me(0, 0)), "now 20", p.rx(p.hello_pr(1, na)), "state ESTABLISHED",
            p.tx(p.hello_me(1, nb)), L.setup_tx(p), "tx -"])


def lost_final(v):
    """15 Lost final HELLO: the peer is still in HELLO and repeats; I answer only after 100 ms."""
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    h1, again = p.hello_me(1, nb), p.hello_pr(0, na)
    pre = [L.up(na), p.tx(p.hello_me(0, 0)), p.rx(p.hello_pr(0, na)), "state ESTABLISHED", p.tx(h1),
           L.setup_tx(p), "tx -"]   # the HELLO(1, b) just taken is lost on its way
    v.case("hs_lost_final_hello_answered_at_100", "15, 8.2: HELLO(0, a) after 100 ms: reply HELLO(1, b)", p,
           [pre, "now 100", p.rx(again), p.tx(h1), "tx -", p.rx(p.hello_pr(1, na)), "tx -", "state ESTABLISHED"])
    v.case("hs_lost_final_hello_repeats_answered", "15, 8.2: 99 ms: no reply; then every repeat after 100 ms is answered", p,
           [pre, "now 99", p.rx(again), "tx -", "now 500", p.rx(again), p.tx(h1), "tx -", "now 1500",
            p.rx(again), p.tx(h1), p.rx(p.hello_pr(1, na)), "tx -", "state ESTABLISHED"])


def repeat(v):
    """HELLO repeat schedule 500, 1000, 2000, 4000, 4000 ms, counted from the moment each HELLO is taken."""
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    h0, r = p.hello_me(0, 0), p.hello_me(0, nb)
    steps = [L.up(na), p.tx(h0), "deadline 500", "now 499", "tx -"]
    for t, nxt in ((500, 1500), (1500, 3500), (3500, 7500), (7500, 11500), (11500, 15500)):
        steps += ["now %d" % t, p.tx(h0), "tx -", "deadline %d" % nxt, "state HELLO"]
    v.case("hs_repeat_schedule", "8.2, 6.5: HELLO now, then after 500, 1000, 2000, 4000, 4000 ms", p, steps)
    v.case("hs_repeat_counts_from_taking", "8.2: the interval counts from the moment the HELLO is taken", p,
           [L.up(na), p.tx(h0), "now 600", p.tx(h0), "deadline 1600", "now 1599", "tx -", "now 1600", p.tx(h0),
            "deadline 3600"])
    v.case("hs_repeat_untouched_by_reply", "8.2: a HELLO of the reply rule does not touch the schedule", p,
           [L.up(na), p.tx(h0), "now 100", p.rx(p.hello_pr(0, 0)), p.tx(r), "tx -", "deadline 500", "now 500",
            p.tx(r), "deadline 1500"])
    q = L.renew(p, L.NEW[0])
    v.case("hs_repeat_restarts_on_entering_hello", "8.2: every entry into HELLO sends now and next after 500 ms, not "
           "after the doubled interval of the first attempt", p,
           [L.nonce(L.NEW[0]), L.up(na), p.tx(h0), "now 500", p.tx(h0), "now 1500", p.tx(h0), "deadline 3500",
            p.rx(p.hello_pr(0, na)), "state ESTABLISHED", p.tx(p.hello_me(1, nb)), L.tail_open(p), "now 1600",
            p.rx(L.CLOSE), L.lost("CLOSE_RECEIVED"), q.tx(q.hello_me(0, 0)), "deadline 2100", "now 2100",
            q.tx(q.hello_me(0, 0)), "deadline 3100"])
    o = L.pa("a")
    v.case("hs_no_repeat_in_open", "8.2, 6.5: the HELLO repeat runs only in state HELLO", o,
           [v.run(o, "open"), "now 60000", "tx -", "state OPEN"])
    v.case("hs_no_repeat_in_established", "8.2, 6.5: no HELLO repeat in ESTABLISHED (own SETUP acknowledged)", o,
           [v.run(o, "estab"), o.rx(L.ACK), "now 9000", "tx -", "state ESTABLISHED"])


def build():
    """Return the text of handshake.linkvec."""
    v = L.Vec("handshake.linkvec: HELLO, versions and sizes of spec 8.1 to 8.4 and 15. Generated by gen_hs_hello.py.")
    v.head.append("A is the phone (nonce 11223344), B the device (A1B2C3D4); times are in ms from the start of the case.")
    for f in (order, lost_final, repeat, gen_hs_hello_b.rules, gen_hs_hello_c.restart, gen_hs_hello_c.versions,
              gen_hs_hello_d.sizes, gen_hs_hello_e.extra, gen_hs_hello_f.extra, gen_hs_hello_g.extra,
              gen_hs_hello_h.extra, gen_dflt_hs.hello):
        f(v)
    return v.text() + "\n"


if __name__ == "__main__":
    sys.exit(L.main(build, "handshake.linkvec", sys.argv[1:]))
