"""Session loss with calls open (spec 7.4, 7.5, 8.7): UNAVAILABLE for the caller; for the callee no event of its own, only SESSION_LOST."""

import copy

import lk_pkt as P
from gen_call_callee import got
from gen_call_caller import inflight
from gen_call_cancel import GOT_CANCELLED
from gen_call_lib import ack, callee, caller, cnl, handshake, rep, req
from lk_out import got_res

CLOSE = P.data(0, P.CLOSE, 0, b"\x00")
LOST = "got event SESSION_LOST arg="


def hello_after(p, nonce, echo=0):
    """The HELLO of the new attempt of link p (new nonce, E = 0, echo_nonce 'echo'; 8.2: peer_nonce is unknown again)."""
    q = copy.copy(p)
    q.nonce = nonce
    return q.tx(q.hello_me(0, echo))


def peer_restart(p, nonce):
    """A HELLO of the peer with another nonce that echoes my nonce: the peer restarted (8.2 step 2a)."""
    pr = p.pr
    return p.rx(P.hello(nonce, p.nonce, 0, max_packet=pr["max_packet"], max_message=pr["max_message"],
                        frag_window=pr["frag_window"], caps=pr["reliable"], names=pr["names"]))


def served(v):
    """A call is being handled (HANDLING) or replied (REPLYING) when the session is lost: no CALL_CANCELLED, no CALL_EXPIRED."""
    b, ref = callee(), "8.7, 7.4: a call in HANDLING when the session is lost: no event but SESSION_LOST (%s)"
    base = [handshake(v, b, True), "nonce A1B2C3E0", b.rx(req(dl=100)[0]), got(1, 100), b.tx(ack())]
    after = ["reply call=1 status=0 payload=08D00F -> NOT_FOUND", "now 150", "tx -"]
    again = lambda t: [hello_after(b, 0xA1B2C3E0), "tx -", "deadline %d" % (t + 500)]
    v.case("served_lost_transport_down", ref % "TRANSPORT_DOWN", b,
           base + ["down", LOST + "TRANSPORT_DOWN", "state CLOSED"] + after)
    v.case("served_lost_close_received", ref % "CLOSE_RECEIVED", b,
           base + [b.rx(CLOSE), LOST + "CLOSE_RECEIVED", "state HELLO", again(0)] + after)
    v.case("served_lost_peer_restart", ref % "PEER_RESTART", b,
           base + [peer_restart(b, 0x11223399), LOST + "PEER_RESTART", "state HELLO", hello_after(b, 0xA1B2C3E0, 0x11223399),
                   "tx -", "deadline 500"] + after)
    v.case("served_lost_local_close", "8.7, 8.5: local close() with a call in HANDLING: no event at all, the CLOSE is sent", b,
           base + ["close reason=0 -> OK", "state CLOSED", b.tx(CLOSE)] + after, SESSIONS_LOST=1)
    v.case("served_lost_retries_while_replying", "8.7, 7.4: REPLYING, the REPLY never acknowledged: RETRIES is the only event", b,
           [handshake(v, b, True), "nonce A1B2C3E0", b.rx(req(dl=20000)[0]), got(1, 20000), b.tx(ack()),
            "reply call=1 status=0 payload=08D00F -> OK", b.tx(rep()[0]), "now 2000", b.tx(rep()[0]), "now 6000", b.tx(rep()[0]),
            "now 14000", LOST + "RETRIES", "state HELLO", again(14000), "reply call=1 status=0 payload=- -> NOT_FOUND"])


def caller_side(v):
    """A call in flight or cancelling when the session is lost: UNAVAILABLE first (not for a cancelled call), then SESSION_LOST."""
    a = caller()
    open_call = [inflight(v, a), a.rx(ack()), "nonce 11223355"]
    v.case("caller_lost_close_received", "7.5, 8.7: CLOSE received: the call completes with UNAVAILABLE, then SESSION_LOST", a,
           open_call + [a.rx(CLOSE), got_res(1, 14), LOST + "CLOSE_RECEIVED", "state HELLO", hello_after(a, 0x11223355), "tx -"])
    v.case("caller_lost_peer_restart", "7.5, 8.7: the peer restarted: UNAVAILABLE, then SESSION_LOST PEER_RESTART", a,
           open_call + [peer_restart(a, 0xA1B2C3E5), got_res(1, 14), LOST + "PEER_RESTART", "state HELLO",
                        hello_after(a, 0x11223355, 0xA1B2C3E5), "tx -"])
    v.case("caller_lost_while_cancelling", "7.4, 8.7: a cancelled call was completed already: only SESSION_LOST, the entry is freed",
           a, [inflight(v, a), a.rx(ack()), "cancel call=1 -> OK", GOT_CANCELLED, a.tx(cnl()), "down", LOST + "TRANSPORT_DOWN",
               "state CLOSED", "cancel call=1 -> NOT_FOUND", "tx -"])
    v.case("caller_lost_queued_request", "7.5, 8.7: a REQUEST that was never taken fails with UNAVAILABLE too", a,
           [handshake(v, a), a.rx(P.data(1, P.PUBLISH, 0, P.h_publish(32) + b"\x01", True)),
            "got message ch=1 id=32 ack=1 payload=01", "call ch=2 id=33 deadline=5000 payload=08D00F -> OK call=1", "down",
            got_res(1, 14), LOST + "TRANSPORT_DOWN", "state CLOSED", "tx -"])
