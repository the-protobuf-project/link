"""Session vectors, part b: CLOSE, closing, transport down and up, PING, a fresh session (spec 8.3, 8.5, 8.7)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, count, got_msg, got_res, publish  # noqa: E402

PUB1 = P.data(1, P.PUBLISH, 0, L.PUB + b"\x01", True)


def close(v):
    """A received CLOSE (any reason byte, or none): session lost, state HELLO, new nonce, then offers at 4000 ms."""
    p = L.pa("a")
    q = L.renew(p, L.NEW[0])
    h0 = q.hello_me(0, 0)
    for name, body in (("reason_0", b"\x00"), ("reason_reserved_77", b"\x4D"), ("no_reason_byte", b"")):
        v.case("close_received_" + name, "8.5: honoured whatever the reason byte; restarts at HELLO with a new nonce", p,
               [L.nonce(L.NEW[0]), v.run(p, "open"), "now 100", p.rx(P.data(0, P.CLOSE, 0, body)),
                L.lost("CLOSE_RECEIVED"), "state HELLO", q.tx(h0), "tx -"])
    v.case("close_received_in_established", "8.3: CLOSE is processed in ESTABLISHED too", p,
           [L.nonce(L.NEW[0]), v.run(p, "estab"), p.rx(L.ACK), "now 100", p.rx(P.data(0, P.CLOSE, 0, b"\x00")),
            L.lost("CLOSE_RECEIVED"), "state HELLO", q.tx(h0), "tx -"])
    v.case("close_in_hello_is_a_stray", "8.3: DATA on channel 0 in HELLO is dropped; the stray rule sends a HELLO", p,
           [L.up(p.nonce), p.tx(p.hello_me(0, 0)), p.rx(P.data(0, P.CLOSE, 0, b"\x00")), count(NOT_ESTABLISHED=1),
            p.tx(p.hello_me(0, 0)), "tx -", "state HELLO"])
    steps = [L.nonce(L.NEW[0]), v.run(p, "open"), "now 100", p.rx(P.data(0, P.CLOSE, 0, b"\x00")),
             L.lost("CLOSE_RECEIVED"), q.tx(h0), "deadline 600"]
    for t, nxt in ((600, 1600), (1600, 3600), (3600, 7600), (7600, 11600), (11600, 15600)):
        steps += ["now %d" % t, q.tx(h0), "tx -", "deadline %d" % nxt]
    v.case("close_received_keeps_offering_at_4000", "8.5, 8.2: HELLO now, then 500, 1000, 2000, 4000, 4000 ms", p, steps)


def closing(v):
    """Local close: CLOSE is the only packet that can be taken, state CLOSED, nothing else is accepted."""
    p = L.pa("a")
    for reason in (0, 1, 2):
        v.case("local_close_reason_%d" % reason, "8.5: close(reason) sends CLOSE with the reason byte; no SESSION_LOST", p,
               [v.run(p, "open"), "close reason=%d -> OK" % reason, "state CLOSED", p.tx(P.data(0, P.CLOSE, 0, bytes([reason]))),
                "tx -", "state CLOSED", count(SESSIONS_LOST=1)])
    v.case("local_close_only_close_can_be_taken", "5.5, 8.5: a pending ACK is not sent; everything received is "
           "dropped (NOT_ESTABLISHED)", p,
           [v.run(p, "open"), p.rx(PUB1), got_msg(1, 32, 1, b"\x01"), "close reason=0 -> OK", "state CLOSED",
            p.rx(P.data(1, P.PUBLISH, 1, L.PUB + b"\x01", True)), p.rx(p.hello_pr(1, p.nonce)),
            count(NOT_ESTABLISHED=2, SESSIONS_LOST=1), p.tx(P.data(0, P.CLOSE, 0, b"\x00")), "tx -", "state CLOSED"])
    e = L.pa("a")
    v.case("local_close_in_established", "8.3: close in ESTABLISHED queues the CLOSE too", e,
           [v.run(e, "estab"), e.rx(L.ACK), "close reason=1 -> OK", "state CLOSED",
            e.tx(P.data(0, P.CLOSE, 0, b"\x01")), "tx -", count(SESSIONS_LOST=1, SESSIONS_OPENED=0)])
    v.case("local_close_in_hello", "8.3, 8.5: from HELLO: CLOSED at once, nothing sent", p,
           [L.up(p.nonce), p.tx(p.hello_me(0, 0)), "close reason=0 -> OK", "state CLOSED", "tx -", "now 5000", "tx -",
            count(SESSIONS_LOST=0)])


def transport(v):
    """Transport down in each state, packets in CLOSED, and 'up' while a session runs (8.3 last row)."""
    p = L.pa("a")
    v.case("transport_down_in_hello", "8.3, 8.7: HELLO to CLOSED at once, nothing is sent, nothing is reported (no "
           "session existed)", p,
           [L.up(p.nonce), p.tx(p.hello_me(0, 0)), "down", "state CLOSED", "tx -", "now 5000", "tx -",
            count(SESSIONS_LOST=0)])
    v.case("transport_down_in_established", "8.3, 8.7: TRANSPORT_DOWN, CLOSED at once, no CLOSE", p,
           [v.run(p, "estab"), p.rx(L.ACK), "down", L.lost("TRANSPORT_DOWN"), "state CLOSED", "tx -"])
    v.case("closed_drops_everything", "8.3: in CLOSED a HELLO, DATA and ACK are dropped (NOT_ESTABLISHED), nothing is sent", p,
           [v.run(p, "open"), "down", L.lost("TRANSPORT_DOWN"), p.rx(p.hello_pr(0, 0)), p.rx(PUB1),
            p.rx(P.ack_final(1, 0, 0)), count(NOT_ESTABLISHED=3), "tx -", "state CLOSED"])
    v.case("up_ignored_in_hello", "8.3: transport up in HELLO is ignored: same nonce, same schedule", p,
           [L.up(p.nonce), p.tx(p.hello_me(0, 0)), "now 300", "up 55667788", "tx -", "deadline 500", "state HELLO"])
    for st, name in (("estab", "ESTABLISHED"), ("open", "OPEN")):
        v.case("up_ignored_in_" + st, "8.3: transport up in a session is ignored", p,
               [v.run(p, st), "now 300", "up 55667788", "tx -", "state " + name])


def ping(v):
    """PING both ways (8.5): answered OK, payload ignored; my PING completes with the mapped status."""
    p = L.pa("a")
    for name, body in (("empty", b""), ("eight_bytes", bytes(range(8)))):
        v.case("ping_from_peer_" + name, "8.5: PING of 0..8 bytes is answered with final ACK OK", p,
               [v.run(p, "open"), p.rx(P.data(0, P.PING, 1, body, True)), p.tx(P.ack_final(0, 0, 1)), "tx -",
                p.rx(P.data(0, P.PING, 2, body, True)), p.tx(P.ack_final(0, 0, 2)), "tx -", "state OPEN"])
    mine = P.data(0, P.PING, 1, b"", True)
    v.case("ping_to_peer", "8.5, 7.5: my PING and its final ACK OK complete the call 0 with OK", p,
           [v.run(p, "open"), "ping -> OK", p.tx(mine), "tx -", p.rx(P.ack_final(0, 0, 1)), got_res(0, 0), "tx -"])
    for status, code in ((4, 12), (5, 9), (7, 3)):
        v.case("ping_answered_with_status_%d" % status, "8.5, 7.5: a non-OK final ACK maps by the table of 7.5", p,
               [v.run(p, "open"), "ping -> OK", p.tx(mine), p.rx(P.ack_final(0, status, 1)), got_res(0, code), "tx -"])
    v.case("ping_busy_is_sent_again", "8.5, 6.6: BUSY: the same PING as a new message after 100 ms", p,
           [v.run(p, "open"), "ping -> OK", p.tx(mine), p.rx(P.ack_final(0, 1, 1)), "tx -", "now 99", "tx -", "now 100",
            p.tx(P.data(0, P.PING, 2, b"", True)), p.rx(P.ack_final(0, 0, 2)), got_res(0, 0), "tx -"])
    v.case("ping_while_ping_in_flight", "6.7, 8.5: one acknowledged message in flight on channel 0: WOULD_BLOCK; "
           "CAN_SEND after the completion", p,
           [v.run(p, "open"), "ping -> OK", p.tx(mine), "ping -> WOULD_BLOCK", count(WOULD_BLOCK=1), "tx -",
            p.rx(P.ack_final(0, 0, 1)), got_res(0, 0), L.ev("CAN_SEND"), "ping -> OK",
            p.tx(P.data(0, P.PING, 2, b"", True)), "tx -", count(WOULD_BLOCK=1)])
    v.case("ping_allowed_in_established", "6.7: channel 0 messages are accepted in ESTABLISHED", p,
           [v.run(p, "estab"), p.rx(L.ACK), "ping -> OK", p.tx(mine), p.rx(P.ack_final(0, 0, 1)), got_res(0, 0),
            "state ESTABLISHED"])
    v.case("ping_refused_in_hello", "6.7: NOT_OPEN in HELLO", p,
           [L.up(p.nonce), p.tx(p.hello_me(0, 0)), "ping -> NOT_OPEN", "tx -"])
    v.case("ping_refused_in_closed", "6.7: NOT_OPEN in CLOSED", p, ["ping -> NOT_OPEN", "tx -"])


def again(x):
    """Steps: one acknowledged publish each way on channel 1, both with seq 0 (a new session starts at 0)."""
    return [publish(1, 32, 1, b"\x01"), x.tx(PUB1), x.rx(P.ack_final(1, 0, 0)), got_res(0, 0), x.rx(PUB1),
            got_msg(1, 32, 1, b"\x01"), x.tx(P.ack_final(1, 0, 0)), "tx -"]


def fresh(v):
    """After a session is lost everything is cleared: sequence numbers, slots, expected numbers."""
    p = L.pa("a")
    n = L.pa("a2", nonce=L.NEW[0], peer=dict(nonce=L.B2))
    r = L.renew(L.peer(p, L.B2), L.NEW[0])
    ref = "8.7: sequence numbers of both directions start at 0 again in the new session"
    for name, end in (("local_close", ["close reason=0 -> OK", p.tx(P.data(0, P.CLOSE, 0, b"\x00"))]),
                      ("transport_down", ["down", L.lost("TRANSPORT_DOWN")])):
        v.case("fresh_session_after_" + name, ref, p, [v.run(p, "open"), again(p), end, v.run(n, "open"), again(n),
            count(SESSIONS_LOST=1, SESSIONS_OPENED=2)])
    close = [L.nonce(L.NEW[0]), v.run(p, "open")]
    over = ["now 100", p.rx(P.data(0, P.CLOSE, 0, b"\x00")), L.lost("CLOSE_RECEIVED"), r.tx(r.hello_me(0, 0)),
            L.reopen(r)]
    v.case("fresh_session_after_close_received", ref, p, [close, again(p), over, again(r)])
    first = P.frag(1, P.PUBLISH, 0, 0, b"\xAA\xBB\xCC", True, 6, L.PUB)
    v.case("fresh_session_clears_reassembly_slot", "8.7, 6.2: the slot of the old session is gone: a continuation "
           "fragment finds none and is answered BUSY", p,
           [close, p.rx(first), "tx -", over, r.rx(P.frag(1, P.PUBLISH, 0, 3, b"\xDD\xEE\xFF", True)),
            r.tx(P.ack_final(1, 1, 0)), "tx -", "state OPEN"])
