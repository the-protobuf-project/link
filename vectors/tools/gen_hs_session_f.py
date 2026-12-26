"""Session vectors, part f: set_mtu smaller while the message is not in flight (spec 4.2): waiting for its resend after BUSY,
accepted with no packet made yet (not polled, behind a higher channel, a CANCEL that waits), a REQUEST after its final ACK."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, call, count, got_res, publish  # noqa: E402
from gen_hs_session_e import PAY, msg  # noqa: E402

SMALL = bytes(range(30))   # a whole PUBLISH at size 40 (34 bytes), fragments at size 20
RP = b"\x01\x02"           # the payload of the REPLY of the peer


def busy_wait(v):
    """6.6, 4.2: BUSY at 0, unit smaller at once, the resend due at 100 is a new message (seq 1) cut for the new size, and the
    REQUEST carries the time left (4900). No loss at 50 ms or later."""
    a = L.pa("mt40", mtu=40)
    for name, kind, payload, new, ref in (
            ("whole_publish", "publish", SMALL, 20, "a whole PUBLISH of 34 bytes, unit 20: resent in fragments"),
            ("fragmented_publish", "publish", PAY, 30, "a PUBLISH of 100 bytes in fragments of 40, unit 30: in fragments of 30"),
            ("fragmented_request", "request", PAY, 30, "a REQUEST of 100 bytes in fragments of 40, unit 30: field 4900")):
        send, cut = msg(kind, payload)
        ch, done = (1, [got_res(0, 0)]) if kind == "publish" else (2, [])
        v.case("mtu_smaller_busy_wait_" + name, "6.6, 4.2: BusyWait is not in flight: " + ref, a,
               [v.run(a, "open"), send, [a.tx(x) for x in cut(40)], a.rx(P.ack_final(ch, P.BUSY, 0)), "set_mtu %d" % new,
                "now 50", "tx -", "state OPEN", "now 100", [a.tx(x) for x in cut(new, 1, 4900)], "tx -",
                a.rx(P.ack_final(ch, 0, 1)), done, "tx -", count(SESSIONS_LOST=0, RETRANSMITS=0), "state OPEN"], io=True)


def not_made(v):
    """4.2: accepted, but no packet made yet (nothing polled): no loss; the packets are cut for the new size; a REQUEST
    carries the time left when its first packet is taken (5000 - 1000)."""
    a = L.pa("mt40", mtu=40)
    for kind, ch, done in (("publish", 1, [got_res(0, 0)]), ("request", 2, [])):
        send, cut = msg(kind, PAY)
        v.case("mtu_smaller_accepted_no_packet_" + kind, "4.2: accepted, nothing polled, unit 20: no loss, cut for 20", a,
               [v.run(a, "open"), send, "set_mtu 20", "now 1000", "state OPEN", [a.tx(x) for x in cut(20, 0, 4000)], "tx -",
                a.rx(P.ack_final(ch, 0, 0)), done, "tx -", count(SESSIONS_LOST=0), "state OPEN"], io=True)


def waiting(v):
    """4.2, 5.5: channel 2 waits for the scheduler behind a message of channel 1 that was made at size 20 and is not affected
    (unit 20, grown to 40, then 30: 30 >= 20): no loss; channel 2 is made at 30 afterwards; its deadline 4500 counts from the
    call (issued at 500), so the field is 4000 when its first packet is taken at 1000."""
    a = L.pa("mt20", mtu=20)
    n40 = bytes(range(40))
    one = P.split(1, P.PUBLISH, 0, L.PUB, n40, 20, True)
    assert len(one) == 3
    two = P.split(2, P.REQUEST, 0, P.h_request(33, 1, 4000), PAY, 30, True)
    v.case("mtu_smaller_accepted_behind_higher_channel", "4.2: channel 2 not made, channel 1 (size 20) unaffected by unit 30", a,
           [v.run(a, "open"), publish(1, 32, 1, n40), a.tx(one[0]), "set_mtu 40", "now 500", call(2, 33, 4500, PAY),
            "set_mtu 30", "now 1000", "state OPEN", [a.tx(x) for x in one[1:]], [a.tx(x) for x in two], "tx -",
            count(SESSIONS_LOST=0), "state OPEN"], io=True)


def cancel_waits(v):
    """4.2, 7.4: call 2 (size 20) holds the position of channel 2; call 1 (its REQUEST was acknowledged) is cancelled: its
    CANCEL waits with no packet made, unit 30: no loss. Call 2's final ACK frees the position and the CANCEL (5 bytes, not
    changed by the size) goes with seq 2."""
    a = L.pa("mt20c", mtu=20)
    req = lambda seq, c: P.data(2, P.REQUEST, seq, P.h_request(33, c, 5000) + b"\x01\x02\x03", True)  # noqa: E731
    v.case("mtu_smaller_cancel_waits_for_position", "4.2, 7.4: a CANCEL accepted, no packet made, is not in flight", a,
           [v.run(a, "open"), call(2, 33, 5000, b"\x01\x02\x03"), a.tx(req(0, 1)), a.rx(P.ack_final(2, 0, 0)),
            call(2, 33, 5000, b"\x01\x02\x03", "OK call=2"), a.tx(req(1, 2)), "set_mtu 40", "now 500",
            "cancel call=1 -> OK", got_res(1, 1), "set_mtu 30", "now 1000", "tx -", "state OPEN", a.rx(P.ack_final(2, 0, 1)),
            a.tx(P.data(2, P.CANCEL, 2, P.h_cancel(1), True)), "tx -", a.rx(P.ack_final(2, 0, 2)), "tx -",
            count(SESSIONS_LOST=0), "state OPEN"], io=True)


def reply_awaited(v):
    """4.2, 7.4: the REQUEST's final ACK came, only the REPLY is awaited: not in flight, unit 30 (below 40): no loss; the REPLY
    completes the call; the next message of channel 2 (seq 1) is cut for 30."""
    a = L.pa("mt40", mtu=40)
    for name, payload in (("fragmented", PAY), ("whole", b"\x01\x02\x03")):
        send, cut = msg("request", payload)
        v.case("mtu_smaller_request_reply_awaited_" + name, "4.2: the REQUEST (%s) has its final ACK: no loss at unit 30" % name,
               a, [v.run(a, "open"), send, [a.tx(x) for x in cut(40)], a.rx(P.ack_final(2, 0, 0)), "set_mtu 30", "now 1000",
                   "tx -", "state OPEN", a.rx(P.data(2, P.REPLY, 0, P.h_reply(1, 0) + RP, True)), got_res(1, 0, RP),
                   a.tx(P.ack_final(2, 0, 0)), "tx -", publish(2, 32, 1, PAY),
                   [a.tx(x) for x in P.split(2, P.PUBLISH, 1, L.PUB, PAY, 30, True)], "tx -", count(SESSIONS_LOST=0),
                   "state OPEN"], io=True)
