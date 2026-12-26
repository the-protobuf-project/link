"""Calls vectors for the rules of 6.6 and 7.4 that the spec states after the check of the two cores: the BUSY that answers the
REQUEST of a cancelled call, and the 9th BUSY of a REPLY and of a CANCEL."""

import lk_pkt as P
from gen_call_lib import PL, ack, caller, callee, cnl, handshake, rep, req
from lk_out import call, got_res, publish

DELAYS = [100, 200, 400, 800, 1600, 3200, 3200, 3200]   # the BUSY resend delays of 6.5, counted from each BUSY ACK


def nine_busy(p, pkt, first_seq):
    """Steps: nine sends of one message, each taken at its time and each answered BUSY at the time it was taken (6.6)."""
    steps, t = [], 0
    for k in range(9):
        steps += [p.tx(pkt(first_seq + k)), p.rx(ack(1, first_seq + k)), "tx -"]
        if k < 8:
            steps += ["now %d" % (t + DELAYS[k] - 1), "tx -", "now %d" % (t + DELAYS[k])]
            t += DELAYS[k]
    return steps


def busy_after_cancel(v):
    """The REQUEST of a cancelled call is answered BUSY: the entry is freed, no CANCEL is sent, the channel's position is
    free at that moment: CAN_SEND once, and an acknowledged publish on the channel is accepted (7.4, 14.4)."""
    a = caller()
    v.case("cancel_issued_request_busy_unblocks_channel", "7.4, 6.7: the REQUEST of a cancelled call is answered BUSY: no CANCEL, "
           "the channel is free", a,
           [handshake(v, a), call(2, 33, 5000, PL), a.tx(req(0, 1, 5000)[0]), "cancel call=1 -> OK", got_res(1, 1),
            publish(2, 32, 1, b"\x01", "WOULD_BLOCK"), a.rx(ack(1, 0)), "got event CAN_SEND", "tx -", "now 5000", "tx -",
            publish(2, 32, 1, b"\x01"), a.tx(P.data(2, P.PUBLISH, 1, P.h_publish(32) + b"\x01", True)), "state OPEN"])


def ninth_busy(v):
    """A REPLY or a CANCEL answered BUSY for its 9th send has no completion: the entry is freed, nothing is reported (6.6), and
    the channel is free (a later acknowledged publish takes the next seq)."""
    b = callee()
    v.case("callee_reply_ninth_busy_frees_entry", "6.6, 14.5: REPLY answered BUSY for the 9th send: entry freed, nothing "
           "reported", b,
           [handshake(v, b, True), b.rx(req(0, 1, 60000)[0]), "got request ch=2 id=33 call=1 deadline=60000 payload=08D00F",
            b.tx(ack(0, 0)), "reply call=1 status=0 payload=08D00F -> OK", nine_busy(b, lambda s: rep(s, 1, 0)[0], 0), "tx -",
            "deadline -", "reply call=1 status=0 payload=- -> NOT_FOUND", "state OPEN"])
    a = caller()
    v.case("cancel_ninth_busy_frees_entry", "6.6, 14.4: CANCEL answered BUSY for the 9th send: entry freed, nothing reported", a,
           [handshake(v, a), call(2, 33, 60000, PL), a.tx(req(0, 1, 60000)[0]), a.rx(ack(0, 0)), "tx -",
            "cancel call=1 -> OK", got_res(1, 1), nine_busy(a, lambda s: cnl(s, 1), 1), "tx -", "deadline -",
            publish(2, 32, 1, b"\x01"), a.tx(P.data(2, P.PUBLISH, 10, P.h_publish(32) + b"\x01", True)), "state OPEN"])
