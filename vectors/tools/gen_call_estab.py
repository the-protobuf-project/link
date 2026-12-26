"""Calls as the callee before OPEN (spec 7.3, 5.4 step 3) and max_calls written as 0 (spec 13; api.md 2)."""

from gen_call_callee import got
from gen_call_lib import PL, ack, callee, caller, handshake, rep, req
from lk_out import call, count

REPLY = "reply call=1 status=0 payload=08D00F -> "
ACK0 = ack(0, 0, 0)


def reply_before_open(v):
    """Receive-ready, own SETUP not acknowledged: reply() is NOT_OPEN, the entry waits; after OPEN it is sent; a deadline before OPEN."""
    b = callee("b_estab")
    ref = "7.3, 6.7: receive-ready, not OPEN: "
    v.case("callee_estab_reply_not_open_then_open", ref + "reply() NOT_OPEN; after OPEN it is sent", b,
           [v.run(b, "ready", True), "state ESTABLISHED", b.rx(req()[0]), got(1, 5000), b.tx(ack()), REPLY + "NOT_OPEN", "tx -",
            "now 300", "tx -", b.rx(ACK0), "got event OPEN arg=3", "state OPEN", REPLY + "OK", b.tx(rep()[0]), "tx -",
            b.rx(ack()), "tx -", REPLY + "NOT_FOUND", "state OPEN"])
    v.case("callee_estab_deadline_before_open", ref + "deadline 1000 passes: CALL_EXPIRED, then NOT_FOUND", b,
           [v.run(b, "ready", True), b.rx(req(dl=1000)[0]), got(1, 1000), b.tx(ack()), REPLY + "NOT_OPEN", "now 999", "tx -",
            "now 1000", "got event CALL_EXPIRED arg=1", count(CALLS_EXPIRED=1), REPLY + "NOT_FOUND", "tx -", b.rx(ACK0),
            "got event OPEN arg=3", "state OPEN", REPLY + "NOT_FOUND", "tx -"])


def max_calls(v):
    """max_calls 0 (default 4): the fifth open call is WOULD_BLOCK at the caller, the fifth REQUEST is BUSY at the callee."""
    a = caller("a_z_max_calls", zero=("max_calls",))
    steps = [handshake(v, a)]
    for n in (1, 2, 3, 4):
        steps += [call(2, 33, 5000, PL, "OK call=%d" % n), a.tx(req(seq=n - 1, call=n)[0]), a.rx(ack(0, n - 1))]
    v.case("dflt_max_calls_0_caller_four", "13, 6.7: max_calls 0 is the default 4: four calls open, the fifth is WOULD_BLOCK", a,
           steps + [call(2, 33, 5000, PL, "WOULD_BLOCK"), "tx -", "state OPEN"])
    b = callee("b_z_max_calls", zero=("max_calls",))
    steps = [handshake(v, b, True)]
    for n in (1, 2, 3, 4):
        steps += [b.rx(req(seq=n - 1, call=n)[0]), got(n), b.tx(ack(0, n - 1))]
    v.case("dflt_max_calls_0_callee_four", "13, 5.4 step 8: max_calls 0 is the default 4: four calls served, the fifth is BUSY", b,
           steps + [b.rx(req(seq=4, call=5)[0]), b.tx(ack(1, 4)), count(REFUSED_BUSY=1), "tx -", "state OPEN"])
