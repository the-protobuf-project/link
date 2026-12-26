"""Session vectors, part c: a SETUP in flight at a loss, PING timers and CAN_SEND, close in every state, served calls."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, count, got_res  # noqa: E402

CLOSE = P.data(0, P.CLOSE, 0, b"\x00")
MINE = P.data(0, P.PING, 1, b"", True)


def setup_in_flight(v):
    """8.5: SETUP has no completion callback, also when the session is lost with it in flight (the own SETUP is not ack'd)."""
    p = L.pa("a")
    q, r = L.renew(p, L.NEW[0]), L.renew(L.peer(p, L.B2), L.NEW[0])
    rows = [("close_received", p.rx(CLOSE), [L.lost("CLOSE_RECEIVED"), "state HELLO", q.tx(q.hello_me(0, 0))]),
            ("peer_restart", p.rx(L.hp(p, L.B2, 0, p.nonce)),
             [L.lost("PEER_RESTART"), "state HELLO", r.tx(r.hello_me(0, L.B2))]),
            ("local_close", "close reason=0 -> OK", ["state CLOSED", p.tx(CLOSE)]),
            ("transport_down", "down", [L.lost("TRANSPORT_DOWN"), "state CLOSED"])]
    for cause, trigger, out in rows:
        hello = cause in ("close_received", "peer_restart")
        v.case("session_lost_%s_setup_in_flight" % cause, "8.5, 8.7: own SETUP in flight: no completion, only "
               "SESSION_LOST (none for LOCAL_CLOSE)", p,
               [L.nonce(L.NEW[0]) if hello else [], v.run(p, "estab"), "now 1000", trigger, out, "tx -",
                count(SESSIONS_LOST=1, SESSIONS_OPENED=0)], io=True)
    s = L.pa("st20", setup_timeout=20000)
    qs = L.renew(s, L.NEW[0])
    steps = [L.nonce(L.NEW[0]), v.run(s, "estab")]
    for t in (2000, 6000):
        steps += ["now %d" % (t - 1), "tx -", "now %d" % t, L.setup_tx(s)]
    v.case("session_lost_retries_setup_in_flight", "6.4, 8.5, 8.7: setup_timeout 20000: the SETUP's retries end first "
           "(RETRIES at 14000), no completion", s,
           steps + ["now 13999", "tx -", "now 14000", L.lost("RETRIES"), "state HELLO", qs.tx(qs.hello_me(0, 0)),
                    "tx -", "deadline 14500", count(SESSIONS_LOST=1, RETRANSMITS=2)], io=True)


def pings(v):
    """8.5, 6.4, 6.7: a PING is retransmitted; a ping while a SETUP or a PING is in flight is WOULD_BLOCK; CAN_SEND."""
    p = L.pa("a")
    second = P.data(0, P.PING, 2, b"", True)
    v.case("ping_retransmitted_second_ping_would_block", "8.5, 6.4, 6.7: PING sent again at 2000 and 6000 ms; a ping meanwhile is "
           "WOULD_BLOCK; completion, then CAN_SEND", p,
           [v.run(p, "open"), "ping -> OK", p.tx(MINE), "now 1999", "tx -", "now 2000", p.tx(MINE),
            "ping -> WOULD_BLOCK", "now 5999", "tx -", "now 6000", p.tx(MINE), "tx -", p.rx(P.ack_final(0, 0, 1)),
            got_res(0, 0), L.ev("CAN_SEND"), "ping -> OK", p.tx(second), "tx -", count(RETRANSMITS=2, WOULD_BLOCK=1)])
    v.case("ping_while_setup_in_flight", "8.5, 6.7: the SETUP is in flight on channel 0: the ping is WOULD_BLOCK; its "
           "final ACK: CAN_SEND, no completion", p,
           [v.run(p, "estab"), "ping -> WOULD_BLOCK", count(WOULD_BLOCK=1), "tx -", p.rx(L.ACK), L.ev("CAN_SEND"),
            "state ESTABLISHED", "ping -> OK", p.tx(MINE), "tx -", count(WOULD_BLOCK=1)])
    q = L.renew(p, L.NEW[0])
    v.case("can_send_flag_cleared_by_session_loss", "6.7, 8.7: a session loss clears the flag without the event: "
           "no CAN_SEND later", p,
           [L.nonce(L.NEW[0]), v.run(p, "open"), "ping -> OK", p.tx(MINE), "ping -> WOULD_BLOCK", "now 100",
            p.rx(CLOSE), got_res(0, 14), L.lost("CLOSE_RECEIVED"), q.tx(q.hello_me(0, 0)), L.reopen(q), "ping -> OK",
            q.tx(MINE), q.rx(P.ack_final(0, 0, 1)), got_res(0, 0), "tx -", count(WOULD_BLOCK=1)])


def closes(v):
    """8.5: close(reason) returns OK in every state; in CLOSED it does nothing; a second close queues no second CLOSE."""
    p = L.pa("a")
    v.case("local_close_in_closed", "8.5: close() in CLOSED returns OK and does nothing", p,
           ["close reason=0 -> OK", "state CLOSED", "tx -", count(SESSIONS_LOST=0)])
    v.case("local_close_twice_one_close", "8.5: no second CLOSE while one is queued; none after it was taken", p,
           [v.run(p, "open"), "close reason=1 -> OK", "close reason=2 -> OK", "state CLOSED",
            p.tx(P.data(0, P.CLOSE, 0, b"\x01")), "tx -", "close reason=0 -> OK", "tx -", "state CLOSED",
            count(SESSIONS_LOST=1)])
    n, r = L.pa("a2", nonce=L.NEW[0], peer=dict(nonce=L.B2)), L.renew(L.pa("a2", nonce=L.NEW[0], peer=dict(nonce=L.B2)), L.NEW[1])
    v.case("sessions_lost_local_close_then_close_received", "3.6, 8.7: SESSIONS_LOST counts LOCAL_CLOSE (no event) and "
           "CLOSE_RECEIVED (event)", p,
           [L.nonce(L.NEW[1]), v.run(p, "open"), "close reason=0 -> OK", "state CLOSED", p.tx(CLOSE), "tx -",
            count(SESSIONS_LOST=1), v.run(n, "open"), n.rx(CLOSE), L.lost("CLOSE_RECEIVED"), r.tx(r.hello_me(0, 0)),
            count(SESSIONS_LOST=2, SESSIONS_OPENED=2), "state HELLO"])
    v.case("sessions_lost_local_close_from_established", "3.6, 8.7: LOCAL_CLOSE in ESTABLISHED counts as a loss, no event; in "
           "HELLO nothing is counted", p,
           [L.up(p.nonce), p.tx(p.hello_me(0, 0)), "close reason=0 -> OK", "state CLOSED", count(SESSIONS_LOST=0),
            v.run(n, "estab"), "close reason=0 -> OK", "state CLOSED", n.tx(P.data(0, P.CLOSE, 0, b"\x00")), "tx -",
            count(SESSIONS_LOST=1, SESSIONS_OPENED=0)])
    v.case("transport_down_in_closed", "8.3: transport down in CLOSED: nothing happens, nothing is reported", p,
           ["down", "state CLOSED", "tx -", count(SESSIONS_LOST=0)])


def served(v):
    """8.7, 7.4: the calls being served are freed by a session loss with no event of their own."""
    p = L.pa("a")
    q = L.renew(p, L.NEW[0])
    rq = P.data(2, P.REQUEST, 0, P.h_request(33, 1, 300) + b"\x01", True)
    v.case("session_lost_with_served_call", "8.7: a call being handled: no CALL_CANCELLED or CALL_EXPIRED, only SESSION_LOST "
           "(not even at 300 ms)", p,
           [L.nonce(L.NEW[0]), v.run(p, "open"), p.rx(rq), "got request ch=2 id=33 call=1 deadline=300 payload=01",
            p.tx(P.ack_final(2, 0, 0)), "now 100", p.rx(CLOSE), L.lost("CLOSE_RECEIVED"), q.tx(q.hello_me(0, 0)),
            "now 350", "tx -", count(CALLS_EXPIRED=0, SESSIONS_LOST=1), "state HELLO"])
