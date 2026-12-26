"""BUSY and backpressure (spec 6.6, 6.7), for reliability.linkvec."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, count, got_res, pair, pl, pub, sent  # noqa: E402
from lk_out import call  # noqa: E402

PAY = bytes.fromhex("08D00F")


def request(seq, remaining):
    """The REQUEST of call 1 (id 33, channel 2) with the deadline field 'remaining'."""
    return P.data(2, P.REQUEST, seq, P.h_request(33, 1, remaining) + PAY, True)


def nine_sends(v):
    """BUSY: resend as a new message after 100, 200, ... 3200 ms, nine sends, then the result."""
    a = pair("A")
    delays, steps, t = [min(100 << k, 3200) for k in range(8)], [v.run(a, "open"), sent(a, 0)], 0
    for k in range(8):
        steps += [a.rx(P.ack_final(1, 1, k)), "deadline %d" % (t + delays[k]),
                  "now %d" % (t + delays[k] - 1), "tx -", "now %d" % (t + delays[k]), a.tx(pub(k + 1)), "tx -"]
        t += delays[k]
    steps += [a.rx(P.ack_final(1, 1, 8)), got_res(0, 8), "tx -", "deadline -", count(RETRANSMITS=0), "state OPEN",
              sent(a, 9)]
    v.case("busy_nine_sends", "6.6: delays 100 200 400 800 1600 3200 3200 3200, a new seq each time, BUSY for the 9th is RESOURCE_EXHAUSTED",
           a, steps)
    v.case("busy_then_ok", "6.6: after BUSY the resend (seq 1) is acknowledged OK", a,
           [v.run(a, "open"), sent(a, 0), a.rx(P.ack_final(1, 1, 0)), "deadline 100", "now 100", a.tx(pub(1)),
            a.rx(P.ack_final(1, 0, 1)), got_res(0, 0), "tx -", "deadline -"])
    v.case("busy_old_copy_unsolicited", "14.2: in BusyWait a repeat of the BUSY ACK matches nothing: UNSOLICITED_ACK", a,
           [v.run(a, "open"), sent(a, 0), a.rx(P.ack_final(1, 1, 0)), a.rx(P.ack_final(1, 1, 0)), count(UNSOLICITED_ACK=1),
            "deadline 100", "now 100", a.tx(pub(1)), a.rx(P.ack_final(1, 0, 1)), got_res(0, 0)])
    v.case("busy_wait_ignores_ok_ack", "14.2: in BusyWait a final ACK OK for the old seq is dropped (UNSOLICITED_ACK)", a,
           [v.run(a, "open"), sent(a, 0), a.rx(P.ack_final(1, 1, 0)), a.rx(P.ack_final(1, 0, 0)), count(UNSOLICITED_ACK=1),
            "tx -", "deadline 100"])
    v.case("busy_request_deadline_remaining", "6.6, 7.4: the resent REQUEST carries the time remaining (5000 - 150)", a,
           [v.run(a, "open"), call(2, 33, 5000, PAY), a.tx(request(0, 5000)), "now 50", a.rx(P.ack_final(2, 1, 0)), "now 149",
            "tx -", "now 150", a.tx(request(1, 4850)), "tx -", a.rx(P.ack_final(2, 0, 1)), "state OPEN"])
    v.case("busy_request_deadline_when_taken", "6.6, 7.4: resend due at 150 ms, taken at 300: the field is 4700 (time left when "
           "taken)", a,
           [v.run(a, "open"), call(2, 33, 5000, PAY), a.tx(request(0, 5000)), "now 50", a.rx(P.ack_final(2, 1, 0)), "now 300",
            a.tx(request(1, 4700)), "tx -", a.rx(P.ack_final(2, 0, 1)), "state OPEN"])


def backpressure(v):
    """WOULD_BLOCK while in flight and in BusyWait, CAN_SEND after (6.6, 6.7)."""
    a, pk = pair("A"), P.split(3, 0, 0, P.h_publish(32), pl(40), 20, True)
    v.case("would_block_in_flight_can_send", "6.7: a REQUEST in flight blocks acknowledged sends; CAN_SEND when its ACK frees the channel", a,
           [v.run(a, "open"), call(2, 33, 5000, PAY), a.tx(request(0, 5000)),
            "publish ch=2 id=32 ack=1 payload=01 -> WOULD_BLOCK", count(WOULD_BLOCK=1), a.rx(P.ack_final(2, 0, 0)),
            "got event CAN_SEND", "publish ch=2 id=32 ack=1 payload=03 -> OK", a.tx(pub(1, True, ch=2, payload=b"\x03"))])
    s2 = pair("A")
    v.case("would_block_best_effort_not_blocked", "6.7: only acknowledged sends wait; the slot of the best-effort message is "
           "freed when its packet is taken: CAN_SEND", s2,
           [v.run(s2, "open"), sent(s2, 0), "publish ch=1 id=32 ack=1 payload=02 -> WOULD_BLOCK",
            "publish ch=1 id=32 ack=0 payload=03 -> OK", s2.tx(pub(0, False, payload=b"\x03")), "got event CAN_SEND",
            count(WOULD_BLOCK=1)])
    v.case("would_block_busy_wait_can_send", "6.6: BusyWait holds the channel (WOULD_BLOCK); CAN_SEND after the resend is acked", a,
           [v.run(a, "open"), call(2, 33, 5000, PAY), a.tx(request(0, 5000)), a.rx(P.ack_final(2, 1, 0)),
            "publish ch=2 id=32 ack=1 payload=01 -> WOULD_BLOCK", "now 100", a.tx(request(1, 4900)),
            "publish ch=2 id=32 ack=1 payload=01 -> WOULD_BLOCK", count(WOULD_BLOCK=2), a.rx(P.ack_final(2, 0, 1)),
            "got event CAN_SEND", "publish ch=2 id=32 ack=1 payload=01 -> OK", a.tx(pub(2, True, ch=2))])
    s1 = pair("A", tx_slots=1)
    be = P.split(2, 0, 0, P.h_publish(32), pl(40), 20, False)
    v.case("would_block_no_slot_can_send", "6.7: a best-effort message holds its slot until all its packets are taken", s1,
           [v.run(s1, "open"), "publish ch=2 id=32 ack=0 payload=%s -> OK" % pl(40).hex().upper(),
            "publish ch=1 id=32 ack=0 payload=01 -> WOULD_BLOCK", s1.tx(be[0]), s1.tx(be[1]),
            "publish ch=1 id=32 ack=0 payload=01 -> WOULD_BLOCK", s1.tx(be[2]), "got event CAN_SEND",
            "publish ch=1 id=32 ack=0 payload=01 -> OK", s1.tx(pub(0, False)), count(WOULD_BLOCK=2)])
