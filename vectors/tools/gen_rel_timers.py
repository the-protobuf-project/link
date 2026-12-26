"""The retransmission timer and the call deadlines, for reliability.linkvec (spec 6.4, 6.5, 7.4)."""

import copy
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, count, got_res, pair, pl, pub, sent  # noqa: E402
from lk_out import call, publish  # noqa: E402

HDR = P.h_publish(32)
SEQ0 = pub(0)
PING = P.data(0, P.PING, 1, b"", True)


def exhaust(v, name, ref, p, delays, first=None, pkt=SEQ0):
    """A message never answered: len(delays) - 1 retransmissions at the given timeouts, then RETRIES: the completion
    (UNAVAILABLE), SESSION_LOST, and the HELLO of the new attempt: new nonce, echo 0 (8.2, 8.7), repeat in 500 ms."""
    steps = [v.run(p, "open"), "nonce 11223355", first or sent(p, 0), "deadline %d" % delays[0]]
    t = 0
    for k in range(1, len(delays)):
        t += delays[k - 1]
        steps += ["now %d" % t, p.tx(pkt), count(RETRANSMITS=k), "tx -", "deadline %d" % (t + delays[k])]
    t += delays[-1]
    q = copy.copy(p)
    q.nonce = 0x11223355
    steps += ["now %d" % t, got_res(0, 14), "got event SESSION_LOST arg=RETRIES", "state HELLO",
              count(RETRANSMITS=len(delays) - 1, SESSIONS_LOST=1), q.tx(q.hello_me(0, 0)), "tx -", "deadline %d" % (t + 500)]
    v.case(name, ref, p, steps)


def whole(v):
    """Whole message: 400 ms doubling to 3200 with 5 retransmissions; RELIABLE 2000, 4000, 8000 with 2."""
    n, r = pair("A", reliable=0), pair("A")
    exhaust(v, "timer_progress_mode_to_session_lost", "6.4, 6.5: 400, 800, 1600, 3200, 3200, 3200 ms, 5 retransmissions, RETRIES",
            n, [400, 800, 1600, 3200, 3200, 3200])
    exhaust(v, "timer_reliable_mode_to_session_lost", "6.4, 6.5: RELIABLE 2000, 4000, 8000 ms, 2 retransmissions, RETRIES",
            r, [2000, 4000, 8000])
    exhaust(v, "timer_ping_to_session_lost", "8.5, 6.4: a PING is an acknowledged message of channel 0: 2000, 4000, 8000 ms, RETRIES",
            r, [2000, 4000, 8000], ["ping -> OK", r.tx(PING)], PING)
    v.case("timer_not_before_deadline", "1, 6.4: a timer fires when now >= its deadline, not before", n,
           [v.run(n, "open"), sent(n, 0), "now 399", "tx -", "deadline 400", count(RETRANSMITS=0), "now 400", n.tx(SEQ0),
            count(RETRANSMITS=1), "deadline 1200"])
    v.case("timer_final_ack_stops", "6.4: the final ACK stops the retransmission timer", n,
           [v.run(n, "open"), sent(n, 0), "now 400", n.tx(SEQ0), n.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "deadline -",
            "now 5000", "tx -", count(RETRANSMITS=1, SESSIONS_LOST=0), "state OPEN"])


def fragments(v):
    """Fragments: RELIABLE repeats from offset 0; progress ACKs rewind to acked_offset and reset retries and timeout."""
    n, r, pk = pair("A", reliable=0), pair("A"), P.split(3, 0, 0, HDR, pl(40), 20, True)
    pub3 = publish(3, 32, 1, pl(40))
    v.case("timer_reliable_resend_from_offset_0", "6.1, 6.4: both RELIABLE: a retransmission repeats the message from offset 0", r,
           [v.run(r, "open"), pub3, [r.tx(x) for x in pk], "deadline 2000", "now 2000", [r.tx(x) for x in pk], "tx -",
            count(RETRANSMITS=3), "deadline 6000", r.rx(P.ack_final(3, 0, 0)), got_res(0, 0), "deadline -"])
    v.case("timer_progress_resend_from_acked_offset", "6.4: progress ACKs: next_offset = acked_offset, here 14", n,
           [v.run(n, "open"), pub3, [n.tx(x) for x in pk], "now 100", n.rx(P.ack_progress(3, 0, 14)), "deadline 500",
            "now 500", n.tx(pk[1]), n.tx(pk[2]), "tx -", count(RETRANSMITS=2), "deadline 1300"])
    v.case("timer_progress_ack_resets_timeout", "6.3, 6.4: a progress ACK that advances resets retries and timeout to 400", n,
           [v.run(n, "open"), pub3, [n.tx(x) for x in pk], "now 400", [n.tx(x) for x in pk], count(RETRANSMITS=3),
            "deadline 1200", "now 600", n.rx(P.ack_progress(3, 0, 14)), "deadline 1000", "now 1000", n.tx(pk[1]), n.tx(pk[2]),
            "tx -", count(RETRANSMITS=5), "deadline 1800"])
    v.case("timer_starved_channel_one_retry", "6.4: after an expiry the timer is armed only when a packet is taken: one retry", r,
           [v.run(r, "open"), sent(r, 0, ch=3), "now 2000", "publish ch=1 id=32 ack=0 payload=%s -> OK" % pl(40).hex().upper(),
            [r.tx(x) for x in P.split(1, 0, 0, HDR, pl(40), 20, False)[:1]], "deadline -", "now 6000",
            [r.tx(x) for x in P.split(1, 0, 0, HDR, pl(40), 20, False)[1:2]], "now 9000",
            [r.tx(x) for x in P.split(1, 0, 0, HDR, pl(40), 20, False)[2:]], "now 9500", r.tx(pub(0, ch=3)),
            count(RETRANSMITS=1, SESSIONS_LOST=0), "deadline 13500", r.rx(P.ack_final(3, 0, 0)), got_res(0, 0)])


def calls(v):
    """The call deadline: the caller counts from the call, the callee from delivery."""
    a = pair("A")
    req = P.data(2, P.REQUEST, 0, P.h_request(33, 1, 1000) + bytes.fromhex("08D00F"), True)
    v.case("timer_call_deadline_caller", "7.4, 6.5: expiry: DEADLINE_EXCEEDED, then a CANCEL after the REQUEST's final ACK OK", a,
           [v.run(a, "open"), call(2, 33, 1000, bytes.fromhex("08D00F")), a.tx(req), a.rx(P.ack_final(2, 0, 0)), "deadline 1000",
            "now 999", "tx -", "now 1000", got_res(1, 4), count(CALLS_EXPIRED=1), a.tx(P.data(2, P.CANCEL, 1, P.h_cancel(1), True)),
            "deadline 3000", "now 1100", a.rx(P.ack_final(2, 0, 1)), "deadline -", "state OPEN"])
    rq = P.data(2, P.REQUEST, 0, P.h_request(33, 1, 5000) + b"\x01", True)
    v.case("timer_call_deadline_callee", "7.4, 6.5: the callee deadline starts at delivery (100 ms), expiry tells the handler", a,
           [v.run(a, "open"), "now 100", a.rx(rq), "got request ch=2 id=33 call=1 deadline=5000 payload=01",
            a.tx(P.ack_final(2, 0, 0)), "deadline 5100", "now 5099", "tx -", "now 5100", "got event CALL_EXPIRED arg=1",
            count(CALLS_EXPIRED=1), "tx -", "deadline -", "state OPEN"])
