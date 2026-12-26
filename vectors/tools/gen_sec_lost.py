"""Security vectors: setup_timeout after a refused handshake (spec 8.6, 10.3): close(), a second refusal, a new session."""

import lk_pkt as P
from gen_sec_lib import ack, got_ref, go, la, lb, lost, noprot, refcount
from gen_sec_tx import later_session
from lk_seal import WRONG, secure
from lk_seal_flow import Flow, stages
from lk_seal_pair import SPair

OK = P.ack_final(0, 0, 0)
CLOSE = "close reason=2 -> OK"
NEXT = 0x5566AA01  # the nonce the source gives for the new attempt


def session(q, upto):
    """The steps of the standard handshake of session q up to 'upto', without the 'up' step (the link is in state HELLO)."""
    return [s for s in stages(q, False)[upto] if not str(s).startswith("up ")]


def refused_initiator(v, p):
    """An initiator B whose message 2 is refused AUTH (a wrong key at the peer): the event at once, the plain final ACK."""
    wrong = secure(0, p.run(psk=WRONG).payload(2))
    return [go(v, p, "estab"), p.rx(OK), p.rx(wrong), got_ref(8), p.tx(ack(8, 0)), "tx -"]


def refused_responder(v, p):
    """A responder A, keyed after its message 2, whose message 2 is answered AUTH by a plain final ACK: the event at once."""
    run = p.run()
    return [go(v, p, "estab"), p.rx(secure(0, run.payload(1))), p.tx(OK), p.tx(secure(0, run.payload(2))),
            p.rx(ack(8, 0)), got_ref(8), "tx -"]


def close_before_timeout(v):
    """close() after SECURITY_REFUSED and before setup_timeout: state CLOSED, no SESSION_LOST, the timer is gone (8.5, 8.6)."""
    end = ["now 10000", "tx -", "state CLOSED"]
    p = lb("cl")
    v.case("close_after_refusal_not_keyed_sends_no_close", "8.5, 3.7, 8.6: refused, not keyed: close(2) sends no CLOSE; CLOSED", p,
           [refused_initiator(v, p), "now 5000", CLOSE, "state CLOSED", "tx -", end])
    p = la("cl")
    f = Flow(p, 0, 0)
    v.case("close_after_refusal_keyed_sends_sealed_close", "8.5, 3.7, 8.6: refused, keyed: close(2): the CLOSE, sealed; CLOSED", p,
           [refused_responder(v, p), "now 5000", CLOSE, "state CLOSED", f.tx(P.data(0, P.CLOSE, 0, b"\x02")), "tx -", end])
    p = lb("cl_floor", mtu=40)
    v.case("close_after_unit_floor_refusal", "8.5, 10.3: below the floor, nothing started: close(2) sends no CLOSE; CLOSED", p,
           [go(v, p, "hello"), p.rx(p.hello_pr(1, p.nonce)), got_ref(2), "state ESTABLISHED", p.tx(p.hello_me(1, p.pr["nonce"])),
            "tx -", "now 5000", CLOSE, "state CLOSED", "tx -", end])


def second_refusal(v):
    """A second refusal in the same session reports nothing (8.6: once per session); the answer and the counter still follow."""
    p = lb("sr")
    wrong = secure(0, p.run(psk=WRONG).payload(2))
    v.case("second_refusal_message_2_after_own_message_1_refused", "8.6, 10.3: message 1 refused UNKNOWN_ID, then message 2 AUTH: "
           "one event", p,
           [go(v, p, "estab"), p.rx(ack(3, 0)), got_ref(3), "tx -", p.rx(wrong), p.tx(ack(8, 0)), "tx -", refcount(8), lost(p)])
    v.case("second_refusal_own_message_1_after_message_2_refused", "8.6, 10.3: message 2 refused AUTH, then message 1 "
           "answered UNSUPPORTED: one event", p,
           [go(v, p, "estab"), p.rx(wrong), got_ref(8), p.tx(ack(8, 0)), "tx -", p.rx(ack(4, 0)), "tx -", refcount(8), lost(p)])


def new_session(v):
    """After SETUP_TIMEOUT the new session runs a new handshake with fresh ephemeral keys and opens (8.6, 8.7)."""
    p, q = lb("ns"), SPair("ns2", role="B", nonce=NEXT, sess=2)
    v.case("refused_then_new_session_opens_initiator", "8.6, 8.7: wrong key at the peer: SETUP_TIMEOUT; the next handshake "
           "(second ephemeral key) opens", p,
           [refused_initiator(v, p), lost(p, False), later_session(q), "tx -", "state OPEN", refcount(8)])
    p, q = la("ns"), SPair("ns2", role="A", nonce=NEXT, sess=2)
    v.case("refused_then_new_session_opens_responder", "8.6, 8.7: own message 2 answered AUTH (a forged ACK): SETUP_TIMEOUT; "
           "the next handshake opens", p,
           [refused_responder(v, p), "now 2000", "tx -", lost(p, False), later_session(q), "tx -", "state OPEN", noprot()])
    p, q = lb("ns"), SPair("ns2", role="B", nonce=NEXT, sess=2)
    wrong = secure(0, q.run(psk=WRONG).payload(2))
    again = [session(q, "estab"), q.rx(OK), q.rx(wrong), got_ref(8), q.tx(ack(8, 0)), "tx -"]
    v.case("wrong_key_one_quiet_retry_per_setup_timeout", "8.6: a wrong key gives one attempt per setup_timeout: loss at 10000, "
           "again at 20000", p,
           [refused_initiator(v, p), lost(p, False), again, lost(q, True, NEXT + 1, 20000), "tx -", noprot(AUTH=2)])
