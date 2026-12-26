"""What the caller sees without a REPLY (spec 7.5), the BUSY resends, call ids, a full table, local refusals."""

import lk_pkt as P
from gen_call_caller import inflight
from gen_call_lib import PL, ack, caller, handshake, rep, req
from lk_out import call, got_res, publish

ROWS = [("unknown_id", 3, 12), ("no_handler", 6, 12), ("too_large", 2, 3), ("malformed", 7, 3),
        ("unsupported", 4, 12), ("not_open", 5, 9), ("reserved_8", 8, 13), ("reserved_15", 15, 13)]


def table_7_5(v):
    """Every row of the 7.5 table that a final ACK causes, then the entry is free (no CANCEL, no resend)."""
    a = caller()
    for name, st, code in ROWS:
        v.case("caller_ack_%s" % name, "7.5: REQUEST final ACK %d completes the call with %d" % (st, code), a,
               [inflight(v, a), a.rx(ack(st, 0)), got_res(1, code), "tx -", "now 5000", "tx -", "state OPEN"])
    v.case("caller_ack_error_frees_entry", "7.5, 14.4: after an error ACK the channel and the entry are free", a,
           [inflight(v, a), a.rx(ack(3, 0)), got_res(1, 12), call(2, 33, 5000, PL, "OK call=2"),
            a.tx(req(seq=1, call=2)[0]), "state OPEN"])
    v.case("caller_busy_resends_exhausted", "7.5, 6.6: BUSY to every one of 9 sends: RESOURCE_EXHAUSTED", a,
           busy_steps(v, a))
    v.case("caller_session_lost_close", "7.5, 8.7: close() fails the open call with UNAVAILABLE; no SESSION_LOST event, one loss counted", a,
           [inflight(v, a), a.rx(ack()), "close reason=0 -> OK", got_res(1, 14), a.tx(P.data(0, P.CLOSE, 0, b"\x00")),
            "tx -", "state CLOSED"], SESSIONS_LOST=1)
    v.case("caller_session_lost_down", "7.5, 8.7: transport down fails the open call with UNAVAILABLE, then SESSION_LOST", a,
           [inflight(v, a), "down", got_res(1, 14), "got event SESSION_LOST arg=TRANSPORT_DOWN", "tx -", "state CLOSED"])
    v.case("caller_publish_final_ack_mapped", "7.5: an acknowledged publish maps its final status (TOO_LARGE: 3)", a,
           [handshake(v, a), publish(1, 32, 1, b"\x01"), a.tx(P.data(1, 0, 0, P.h_publish(32) + b"\x01", True)),
            a.rx(ack(2, 0, 1)), got_res(0, 3), "tx -"])
    v.case("caller_ping_final_ack_mapped", "7.5, 8.5: a PING maps its final status (UNSUPPORTED: 12)", a,
           [handshake(v, a), "ping -> OK", a.tx(P.data(0, P.PING, 1, b"", True)), a.rx(ack(4, 1, 0)), got_res(0, 12),
            "tx -"])


def busy_steps(v, a):
    """The 9 sends of one REQUEST (deadline 60000) with BUSY after each; resends after 100, 200, ... 3200 ms."""
    dl, t = 60000, 0
    steps = [handshake(v, a), call(2, 33, dl, PL), a.tx(req(dl=dl)[0]), a.rx(ack(1, 0))]
    for n, delay in enumerate((100, 200, 400, 800, 1600, 3200, 3200, 3200), 1):
        steps += ["now %d" % (t + delay - 1), "tx -"] if n < 3 else []  # just before the delay is over: nothing
        t += delay
        steps += ["now %d" % t, a.tx(req(seq=n, dl=dl - t)[0])]
        steps.append(a.rx(ack(1, n)))
    return steps + [got_res(1, 8), "tx -", "now 40000", "tx -", "state OPEN"]


def ids_and_tables(v):
    """Call ids count up from 1 (7.4); a full table of issued calls is WOULD_BLOCK (6.7)."""
    a = caller()
    steps = [handshake(v, a)]
    for n in (1, 2, 3):
        steps += [call(2, 33, 5000, PL, "OK call=%d" % n), a.tx(req(seq=n - 1, call=n)[0]), a.rx(ack(0, n - 1)),
                  a.rx(rep(seq=n - 1, call=n)[0]), got_res(n, 0, PL), a.tx(ack(0, n - 1))]
    v.case("caller_call_ids_count_up", "7.4: call ids start at 1 in the session and count up", a, steps + ["state OPEN"])
    t = caller("a_c2", max_calls=2)
    v.case("caller_table_full_would_block", "6.7: two calls open, a third is WOULD_BLOCK until one is complete", t,
           [handshake(v, t), call(2, 33, 5000, PL), t.tx(req()[0]), t.rx(ack()), call(2, 33, 5000, PL, "OK call=2"),
            t.tx(req(seq=1, call=2)[0]), t.rx(ack(0, 1)), call(2, 33, 5000, PL, "WOULD_BLOCK"), "tx -",
            t.rx(rep(call=1)[0]), got_res(1, 0, PL), "got event CAN_SEND", t.tx(ack()), call(2, 33, 5000, PL, "OK call=3"),
            t.tx(req(seq=2, call=3)[0]), "state OPEN"])


def refusals(v):
    """A call refused locally sends nothing (6.7): deadline outside 1..2097151, absent channel, id, size, state."""
    a = caller()
    v.case("caller_call_refused_locally", "6.7: INVALID_ARGUMENT, UNKNOWN_ID, TOO_LARGE; nothing is sent", a,
           [handshake(v, a), call(2, 33, 0, PL, "INVALID_ARGUMENT"), call(2, 33, 2097152, PL, "INVALID_ARGUMENT"),
            call(9, 33, 5000, PL, "INVALID_ARGUMENT"), call(2, 99, 5000, PL, "UNKNOWN_ID"),
            call(2, 33, 5000, bytes(257), "TOO_LARGE"), "tx -", "state OPEN"])
    v.case("caller_call_not_open", "6.7: a call before the state is OPEN: NOT_OPEN", a,
           [call(2, 33, 5000, PL, "NOT_OPEN"), "tx -", "state CLOSED"])
