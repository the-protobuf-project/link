"""Examples X2 with the deadline of 7.4: the field of a REQUEST is the time remaining when its first packet is taken."""

import lk_pkt as P
from lk_out import call, count, got_res
from lk_pair import Pair
from lk_wire import hx, unhx

PL = unhx("08 D0 0F")


def request(deadline, seq=0):
    """The REQUEST packet of X2 (id 33, call 1) with this deadline field and this seq."""
    return P.split(2, P.REQUEST, seq, P.h_request(33, 1, deadline), PL, 20, True)[0]


def x2_deadline(v):
    """The deadline field counts from the call to the moment the first packet is taken, a retransmission repeats it."""
    a = Pair("a", names=3)
    reply = P.split(2, P.REPLY, 0, P.h_reply(1, 0), PL, 20, True)[0]
    v.case("x2_a_caller_field_when_taken", "7.4, 6.5: the call waited 120 ms before its first packet was taken: "
           "the field is 4880", a,
           [v.run(a, "open"), call(2, 33, 5000, PL), "now 120", a.tx(request(4880)), a.rx(P.ack_final(2, 0, 0)),
            "tx -", a.rx(reply), got_res(1, 0, PL), a.tx(P.ack_final(2, 0, 0)), "tx -", "state OPEN"])
    v.case("x2_a_caller_retransmission_same_bytes", "6.4, 7.4: after ack_timeout (2000 ms) the same packet again, "
           "byte for byte: the field stays 5000", a,
           [v.run(a, "open"), call(2, 33, 5000, PL), a.tx(request(5000)), "now 1999", "tx -", "now 2000",
            a.tx(request(5000)), count(RETRANSMITS=1), a.rx(P.ack_final(2, 0, 0)), "tx -", a.rx(reply),
            got_res(1, 0, PL), a.tx(P.ack_final(2, 0, 0)), "tx -", count(RETRANSMITS=1), "state OPEN"])
    v.case("x2_a_caller_busy_resend_field", "6.6, 7.4: BUSY: a new message after 100 ms; its field is the time "
           "remaining when taken (4900)", a,
           [v.run(a, "open"), call(2, 33, 5000, PL), a.tx(request(5000)), a.rx(P.ack_final(2, 1, 0)), "tx -",
            "now 99", "tx -", "now 100", a.tx(request(4900, 1)), a.rx(P.ack_final(2, 0, 1)), "tx -",
            count(RETRANSMITS=0), "state OPEN"])
    b = Pair("b", role="B", names=3)
    v.case("x2_b_callee_deadline_is_the_field", "7.4: the handler is told the field of the REQUEST, in ms (4880)", b,
           [v.run(b, "open", True), "on_request reply status=0 payload=08D00F -> OK", b.rx(request(4880)),
            "got request ch=2 id=33 call=1 deadline=4880 payload=" + hx(PL), b.tx(P.ack_final(2, 0, 0)),
            b.tx(P.split(2, P.REPLY, 0, P.h_reply(1, 0), PL, 20, True)[0]), "tx -", b.rx(P.ack_final(2, 0, 0)),
            "tx -", "state OPEN"])
