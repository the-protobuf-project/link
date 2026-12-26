"""Calls as the caller (spec 7.1, 7.3, 7.4, 14.4): request and reply, lost packets, Replied, error replies."""

import lk_pkt as P
from gen_call_lib import PL, ack, caller, cnl, handshake, rep, req
from lk_out import call, got_res, publish

DL = 5000


def inflight(v, a, dl=DL):
    """Steps: OPEN, call 1 with deadline dl, the REQUEST taken (final ACK not yet received)."""
    return [handshake(v, a), call(2, 33, dl, PL), a.tx(req(dl=dl)[0])]


def basic(v):
    """X2 as the caller: the deadline in the field, a late REPLY, a scheduler wait, a REPLY twice."""
    a = caller()
    for dl in (1, 100, 5000, 2097151):
        v.case("caller_request_reply_dl%d" % dl, "X2, 7.1: REQUEST with deadline %d ms in its field, REPLY, ACK" % dl, a,
               [inflight(v, a, dl), a.rx(ack()), "tx -", a.rx(rep()[0]), got_res(1, 0, PL), a.tx(ack()), "tx -",
                "state OPEN"])
    v.case("caller_reply_later", "7.4: the REPLY comes at 4999 ms, inside the deadline of 5000 ms", a,
           [inflight(v, a), a.rx(ack()), "now 4999", a.rx(rep()[0]), got_res(1, 0, PL), a.tx(ack()),
            "now 5000", "tx -", "state OPEN"])
    v.case("caller_deadline_from_issue_field_from_take", "7.4: field = time left when the first packet is taken (100 ms "
           "after the call); the deadline counts from the call", a,
           [handshake(v, a), a.rx(P.data(1, P.PUBLISH, 0, P.h_publish(32) + b"\x01", True)),
            "got message ch=1 id=32 ack=1 payload=01", call(2, 33, DL, PL), "now 100", a.tx(ack(0, 0, 1)),
            a.tx(req(dl=4900)[0]), a.rx(ack()), "now 4999", "tx -", "now 5000", "got result call=1 status=4 payload=-",
            "count CALLS_EXPIRED=1", a.tx(cnl()), "tx -"])
    be40, pl40 = P.split(1, P.PUBLISH, 0, P.h_publish(32), bytes(range(40)), 20, False), bytes(range(40))
    for dl, wait in ((1000, 300), (200, 100)):
        v.case("caller_request_field_after_wait_%d" % (dl - wait), "7.4: the REQUEST waits for a 3-packet message of channel 1, "
               "is taken at %d ms: field %d, not %d" % (wait, dl - wait, dl), a,
               [handshake(v, a), publish(1, 32, 0, pl40), call(2, 33, dl, PL), "now %d" % wait, [a.tx(x) for x in be40],
                a.tx(req(dl=dl - wait)[0]), "tx -", a.rx(ack()), "now %d" % (dl - 1), "tx -", "now %d" % dl, got_res(1, 4),
                "count CALLS_EXPIRED=1", a.tx(cnl()), a.rx(ack(0, 1)), "tx -", "state OPEN"])
    v.case("caller_reply_copy_acked_again", "15 reply lost: a second copy of the REPLY (d = 255) is acknowledged "
           "again and not delivered", a,
           [inflight(v, a), a.rx(ack()), a.rx(rep()[0]), got_res(1, 0, PL), a.tx(ack()), a.rx(rep()[0]),
            a.tx(ack()), "tx -", "count STALE_SEQ=1", "state OPEN"])
    v.case("caller_reply_other_channel", "7.3: the channel of a REPLY is not checked; call_id alone decides", a,
           [inflight(v, a), a.rx(ack()), a.rx(rep(ch=3)[0]), got_res(1, 0, PL), a.tx(ack(0, 0, 3)), "tx -"])


def errors(v):
    """REPLY statuses: google.rpc codes with detail, and the reserved 17..255 read as UNKNOWN (7.1)."""
    a = caller()
    for st, shown, pl in ((5, 5, b"\xAB\xCD"), (16, 16, b""), (17, 2, b""), (255, 2, b"")):
        v.case("caller_reply_status_%d" % st, "7.1, 7.5: REPLY status %d is reported as %d" % (st, shown), a,
               [inflight(v, a), a.rx(ack()), a.rx(rep(st=st, pl=pl)[0]), got_res(1, shown, pl), a.tx(ack()),
                "tx -", "state OPEN"])


def unknown(v):
    """7.3: a REPLY or a CANCEL for a call that is not open at this side is answered OK and delivers nothing."""
    a = caller()
    v.case("caller_reply_unknown_call_answered_ok", "7.3: a REPLY for an unknown call_id: dropped, answered OK", a,
           [handshake(v, a), a.rx(rep(0, 9)[0]), a.tx(ack()), "tx -", "state OPEN"])
    v.case("caller_cancel_received_unknown_call_ok", "7.3: a CANCEL for an unknown call_id is answered OK", a,
           [handshake(v, a), a.rx(cnl(0, call=9)), a.tx(ack()), "tx -", "state OPEN"])


def resend(v):
    """A lost REQUEST or final ACK: the same packet again after ack_timeout, both sides RELIABLE (6.4, 6.5)."""
    a = caller()
    q = req(dl=20000)[0]
    v.case("caller_request_sent_again", "6.4: RELIABLE, ack_timeout 2000 then 4000 ms, the same bytes each time", a,
           [inflight(v, a, 20000), "now 1999", "tx -", "now 2000", a.tx(q), "now 5999", "tx -", "now 6000", a.tx(q),
            a.rx(ack()), a.rx(rep()[0]), got_res(1, 0, PL), a.tx(ack()), "tx -", "state OPEN"])
    v.case("caller_request_ack_late", "7.6: the ACK arrives after the REQUEST was sent again; one REPLY completes", a,
           [inflight(v, a, 20000), "now 2000", a.tx(q), a.rx(ack()), "tx -", "now 3000", a.rx(rep()[0]),
            got_res(1, 0, PL), a.tx(ack()), "tx -"])


def replied(v):
    """Replied (7.4, 14.4): the REPLY comes while the REQUEST still waits for its final ACK."""
    a = caller()
    pre = [inflight(v, a, 1000), a.rx(rep()[0]), got_res(1, 0, PL), a.tx(ack()), "tx -"]
    ref = "7.4 Replied: "
    v.case("caller_replied_cancel_not_found", ref + "cancel() returns no such call", a,
           pre + ["cancel call=1 -> NOT_FOUND", "tx -"])
    v.case("caller_replied_deadline_nothing", ref + "a deadline expiry does nothing and is not counted (CALLS_EXPIRED)", a,
           pre + ["now 1000", "tx -", "count CALLS_EXPIRED=0", "state OPEN"])
    v.case("caller_replied_second_reply_ok", ref + "another REPLY is dropped and answered OK", a,
           pre + [a.rx(rep(seq=1, pl=b"\x01")[0]), a.tx(ack(0, 1)), "tx -"])
    v.case("caller_replied_busy_no_resend", ref + "the REQUEST's final ACK BUSY frees the entry, no resend", a,
           pre + [a.rx(ack(1, 0)), "now 100", "tx -", "now 3300", "tx -", "state OPEN"])
    v.case("caller_replied_freed_by_ack", ref + "the final ACK frees the entry, so the deadline finds nothing", a,
           pre + [a.rx(ack()), "now 1000", "tx -", "state OPEN"])
