"""Two calls on one channel (spec 6.6, 6.7, 7.4): X waits for its CANCEL while Y holds the channel's in-flight position."""

import lk_pkt as P
from gen_call_caller import inflight as request_taken
from gen_call_lib import PL, ack, caller, cnl, handshake, rep, req
from lk_out import call, clock, got_res, publish

XDL, YDL = 60, 100   # X issued at 0 (expires at 60), Y issued at 10 (expires at 110, before its BUSY resend at 120)
BUSY_Y = ack(1, 1)   # Y's REQUEST (seq 1) is refused BUSY by the callee
PUB = publish(2, 32, 1, b"\x01")
BLOCKED = publish(2, 32, 1, b"\x01", "WOULD_BLOCK")


def start(v, a):
    """Steps: OPEN; X (call 1) issued at 0, its REQUEST (seq 0) taken and acknowledged OK, the callee does not answer;
    Y (call 2) issued at 10 on the same channel, its REQUEST (seq 1) taken."""
    return [handshake(v, a), call(2, 33, XDL, PL), a.tx(req(0, 1, XDL)[0]), a.rx(ack()), "tx -", "now 10",
            call(2, 33, YDL, PL, "OK call=2"), a.tx(req(1, 2, YDL)[0]), "tx -"]


def x_expires(v, a):
    """Steps: Y is in BusyWait (BUSY at 20); X's deadline passes at 60: DEADLINE_EXCEEDED, its CANCEL has to wait."""
    return [start(v, a), "now 20", a.rx(BUSY_Y), "tx -", "now 59", "tx -", "now 60", got_res(1, 4), "tx -"]


def finish(a, t=130):
    """Steps after X's CANCEL (seq 2) was taken: nothing else is sent; a refused publish sets the flag; the CANCEL's final ACK
    frees the position and the entry: CAN_SEND once, then an acknowledged publish is accepted with seq 3."""
    return ["tx -", "now %d" % t, "tx -", BLOCKED, a.rx(ack(0, 2)), "got event CAN_SEND", "tx -", PUB,
            a.tx(P.data(2, P.PUBLISH, 3, P.h_publish(32) + b"\x01", True)), "tx -", "state OPEN"]


def busywait(v):
    """Y waits for its BUSY resend and ends (deadline or cancel) before it: the REQUEST is dropped, the BUSY had consumed seq 1,
    so X's CANCEL, which takes the position at once, carries seq 2."""
    a = caller()
    ref = "7.4, 6.6, 6.7: X's CANCEL waits while Y is in BusyWait; Y "
    v.case("calls_two_x_cancel_waits_y_deadline_in_busywait", ref + "expires at 110: the CANCEL of X goes at once", a,
           [x_expires(v, a), "now 109", "tx -", "now 110", got_res(2, 4), a.tx(cnl(2, 1)), finish(a)])
    v.case("calls_two_x_cancel_waits_y_cancelled_in_busywait", ref + "is cancelled at 90: the CANCEL of X goes at once", a,
           [x_expires(v, a), "now 90", "tx -", "cancel call=2 -> OK", got_res(2, 1), a.tx(cnl(2, 1)),
            "now 120", finish(a)])


def inflight(v):
    """Y's REQUEST (seq 1) still waits for its final ACK when Y is cancelled or expires: the BUSY that arrives later frees the
    entry (no resend, no CANCEL for Y) and X's CANCEL (seq 2) takes the position."""
    a = caller()
    ref = "7.4, 14.4: X's CANCEL waits for Y's REQUEST; Y "
    v.case("calls_two_x_cancel_waits_y_cancelled_busy_arrives_later", ref + "is cancelled at 70, its BUSY ACK comes at 80", a,
           [start(v, a), "now 60", got_res(1, 4), "tx -", "now 70", "cancel call=2 -> OK", got_res(2, 1), "tx -", "now 80",
            a.rx(BUSY_Y), a.tx(cnl(2, 1)), finish(a, 300)])
    v.case("calls_two_x_cancel_waits_y_expired_busy_arrives_later", ref + "expires at 110, its BUSY ACK comes at 120", a,
           [start(v, a), "now 60", got_res(1, 4), "tx -", "now 110", got_res(2, 4), "tx -", "now 120", a.rx(BUSY_Y),
            a.tx(cnl(2, 1)), finish(a, 300)])


def reply_at_deadline(v):
    """The deadline of a call is due at 1000 and its REPLY arrives at exactly 1000 (clock 1000, then rx): the deadline first
    (DEADLINE_EXCEEDED, the call is Cancelling), then the REPLY is dropped and answered OK (spec 1, 7.4, 14.4); the ACK goes
    before the CANCEL (5.5)."""
    a = caller()
    ref = "1, 7.4, 14.4: deadline due and the REPLY arrives at 1000: DEADLINE_EXCEEDED first; "
    exp = got_res(1, 4)
    v.case("deadline_and_reply_same_time_waiting", ref + "REQUEST acknowledged", a,
           [request_taken(v, a, 1000), a.rx(ack()), "now 999", "tx -", clock(1000), a.rx(rep()[0]), exp, "count CALLS_EXPIRED=1",
            a.tx(ack()), a.tx(cnl()), "tx -", a.rx(ack(0, 1)), "tx -", "state OPEN"])
    v.case("deadline_and_reply_same_time_issued", ref + "REQUEST not acknowledged", a,
           [request_taken(v, a, 1000), "now 999", "tx -", clock(1000), a.rx(rep()[0]), exp, "count CALLS_EXPIRED=1", a.tx(ack()),
            "tx -", "now 1100", a.rx(ack()), a.tx(cnl()), "tx -", a.rx(ack(0, 1)), "tx -", "state OPEN"])


def position_first(v):
    """A refused send set the flag. The REQUEST's final ACK frees its slot and the waiting CANCEL (after cancel() or a deadline)
    takes the channel's position first (6.7, 7.4): CAN_SEND is reported, a send on that channel is WOULD_BLOCK again (flag
    set), one on channel 3 is accepted; the CANCEL's final ACK gives the second CAN_SEND."""
    a = caller()
    other, p3 = publish(3, 32, 1, b"\x01"), P.data(3, P.PUBLISH, 0, P.h_publish(32) + b"\x01", True)
    tail = [a.rx(ack()), "got event CAN_SEND", BLOCKED, other, a.tx(cnl()), a.tx(p3), "tx -", a.rx(ack(0, 1)),
            "got event CAN_SEND", PUB, a.tx(P.data(2, P.PUBLISH, 2, P.h_publish(32) + b"\x01", True)), "tx -", "state OPEN"]
    ref = "6.7, 7.4: the waiting CANCEL takes the freed position before CAN_SEND is reported; after "
    v.case("cancel_takes_position_before_can_send", ref + "cancel()", a,
           [request_taken(v, a), "cancel call=1 -> OK", got_res(1, 1), BLOCKED] + tail)
    v.case("deadline_takes_position_before_can_send", ref + "a deadline", a,
           [request_taken(v, a, 1000), "now 1000", got_res(1, 4), BLOCKED] + tail)
