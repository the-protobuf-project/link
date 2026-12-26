"""Calls as the callee (spec 7.3, 7.4, 14.5): reply inside or after the handler, lost REPLY, repeated REQUEST."""

from gen_call_lib import PL, ack, callee, cnl, handshake, rep, req

GOT = "got request ch=2 id=33 call=%d deadline=%d payload=%s"


def got(call=1, dl=5000, pl=PL):
    """The callback that the handler of a delivered REQUEST records."""
    return GOT % (call, dl, pl.hex().upper() or "-")


def inside_and_later(v):
    """X2 with B as the callee: reply() inside the handler and after it returned (7.3, 14.5)."""
    b = callee()
    for dl in (100, 20000):
        v.case("callee_reply_inside_handler_dl%d" % dl, "X2, 14.5: the handler replies inside; deadline %d ms" % dl, b,
               [handshake(v, b, True), "on_request reply status=0 payload=08D00F -> OK", b.rx(req(dl=dl)[0]),
                got(1, dl), b.tx(ack()), b.tx(rep()[0]), "tx -", b.rx(ack()), "tx -",
                "reply call=1 status=0 payload=08D00F -> NOT_FOUND", "state OPEN"])
    v.case("callee_reply_later", "14.5: the handler returns, reply() comes 200 ms later; the entry is freed by the ACK", b,
           [handshake(v, b, True), b.rx(req()[0]), got(), b.tx(ack()), "tx -", "now 200",
            "reply call=1 status=5 payload=AB -> OK", b.tx(rep(st=5, pl=b"\xAB")[0]), "tx -", b.rx(ack()), "tx -",
            "reply call=1 status=0 payload=- -> NOT_FOUND", b.rx(req(seq=1)[0]), got(), b.tx(ack(0, 1)), "state OPEN"])
    v.case("callee_reply_unknown_call", "14.5: reply() for a call that never existed: no such call", b,
           [handshake(v, b, True), "reply call=4 status=0 payload=- -> NOT_FOUND", "tx -", "state OPEN"])


def handler_replies_then_refuses(v):
    """The handler replies, then returns a result other than OK: ignored, final status OK, HANDLER_BAD_RESULT (7.3)."""
    b = callee()
    for res, extra in (("BUSY", " REFUSED_BUSY=0"), ("NO_HANDLER", " REFUSED_NO_HANDLER=0"), ("NOT_FOUND", ""),
                       ("MALFORMED", "")):
        v.case("callee_reply_inside_then_%s" % res.lower(), "7.3: reply accepted, then %s: final ACK OK, counted" % res, b,
               [handshake(v, b, True), "on_request reply status=0 payload=08D00F -> " + res, b.rx(req()[0]), got(),
                b.tx(ack()), b.tx(rep()[0]), "count HANDLER_BAD_RESULT=1 REFUSED_MALFORMED=0" + extra, "tx -", b.rx(req()[0]),
                b.tx(ack()), "tx -", b.rx(ack()), "tx -", "state OPEN"])


def lost_and_repeated(v):
    """A lost REPLY is sent again (7.6, 15); a repeated REQUEST is acknowledged again, never delivered twice."""
    b = callee()
    r = rep()[0]
    v.case("callee_lost_reply_sent_again", "7.6, 6.4: no ACK for the REPLY: the same bytes after 2000 and 4000 ms more", b,
           [handshake(v, b, True), "on_request reply status=0 payload=08D00F -> OK", b.rx(req(dl=20000)[0]), got(1, 20000),
            b.tx(ack()), b.tx(r), "now 1999", "tx -", "now 2000", b.tx(r), "now 5999", "tx -", "now 6000", b.tx(r), b.rx(ack()),
            "tx -", "now 20000", "tx -", "state OPEN"])
    v.case("callee_reply_later_lost_sent_again", "7.6: a REPLY of reply() after the handler is sent again too", b,
           [handshake(v, b, True), b.rx(req()[0]), got(), b.tx(ack()), "now 100", "reply call=1 status=0 payload=08D00F -> OK",
            b.tx(r), "now 2099", "tx -", "now 2100", b.tx(r), b.rx(ack()), "tx -"])
    v.case("callee_request_repeated", "7.6: a copy of the REQUEST (d = 255) is acknowledged again, not delivered", b,
           [handshake(v, b, True), b.rx(req()[0]), got(), b.tx(ack()), "tx -", "now 2000", b.rx(req()[0]), b.tx(ack()),
            "tx -", "now 2001", b.rx(req()[0]), b.tx(ack()), "count STALE_SEQ=2 REFUSED_MALFORMED=0", "state OPEN"])
    v.case("callee_request_repeated_after_reply", "7.6: a copy of the REQUEST after the REPLY was taken", b,
           [handshake(v, b, True), "on_request reply status=0 payload=08D00F -> OK", b.rx(req()[0]), got(), b.tx(ack()),
            b.tx(r), b.rx(req()[0]), b.tx(ack()), "tx -", b.rx(ack()), "tx -", "count STALE_SEQ=1 REFUSED_MALFORMED=0", "state OPEN"])


def deadlines(v):
    """The callee deadline starts at delivery (7.4, 14.5): expiry, an accepted reply, a fragmented REQUEST."""
    b = callee()
    v.case("callee_deadline_expired", "7.4: delivered at 300 ms, deadline 1000: CALL_EXPIRED at 1300; reply() is NOT_FOUND", b,
           [handshake(v, b, True), "now 300", b.rx(req(dl=1000)[0]), got(1, 1000), b.tx(ack()), "now 1299", "tx -",
            "now 1300", "got event CALL_EXPIRED arg=1", "count CALLS_EXPIRED=1",
            "reply call=1 status=0 payload=08D00F -> NOT_FOUND", "tx -", "state OPEN"])
    v.case("callee_deadline_after_reply_accepted", "7.4, 3.6: an accepted REPLY is sent again after the deadline; the expiry in REPLYING "
           "does nothing", b,
           [handshake(v, b, True), b.rx(req(dl=1000)[0]), got(1, 1000), b.tx(ack()), "now 200",
            "reply call=1 status=0 payload=08D00F -> OK", b.tx(rep()[0]), "now 1000", "tx -", "count CALLS_EXPIRED=0", "now 2200", b.tx(rep()[0]),
            b.rx(ack()), "tx -", "state OPEN"])
    pl = bytes(range(20))
    fr = req(dl=1000, pl=pl)
    assert len(fr) == 2
    v.case("callee_deadline_starts_at_delivery", "7.4: first fragment at 0, last at 300: delivered at 300, expires at 1300", b,
           [handshake(v, b, True), b.rx(fr[0]), "tx -", "now 300", b.rx(fr[1]), got(1, 1000, pl), b.tx(ack()),
            "now 1299", "tx -", "now 1300", "got event CALL_EXPIRED arg=1", "state OPEN"])


def cancels(v):
    """CANCEL at the callee (7.3, 14.5): Handling, any channel, Replying, unknown call."""
    b = callee()
    h = [handshake(v, b, True), b.rx(req()[0]), got(), b.tx(ack())]
    v.case("callee_cancel_handling", "7.3: CANCEL of a call in Handling: handler told, entry freed, no REPLY", b,
           h + [b.rx(cnl()), "got event CALL_CANCELLED arg=1", b.tx(ack(0, 1)), "reply call=1 status=0 payload=- -> NOT_FOUND",
                "tx -", "now 6000", "tx -", "state OPEN"])
    v.case("callee_cancel_other_channel", "7.3: a valid CANCEL is answered OK whatever its channel", b,
           h + [b.rx(cnl(0, ch=3)), "got event CALL_CANCELLED arg=1", b.tx(ack(0, 0, 3)), "tx -", "state OPEN"])
    v.case("callee_cancel_replying", "14.5: CANCEL of a call in Replying: answered OK, no effect, REPLY still sent again", b,
           h + ["reply call=1 status=0 payload=08D00F -> OK", b.tx(rep()[0]), b.rx(cnl()), b.tx(ack(0, 1)), "tx -",
                "now 2000", b.tx(rep()[0]), b.rx(ack()), "tx -", "state OPEN"])
    v.case("callee_cancel_unknown_call", "7.3: CANCEL for an unknown call is answered OK", b,
           [handshake(v, b, True), b.rx(cnl(0, call=9)), b.tx(ack(0, 0)), "tx -", "state OPEN"])
    v.case("callee_reply_for_unknown_call", "7.3: a REPLY for an unknown call is answered OK, nothing delivered", b,
           [handshake(v, b, True), b.rx(rep(0, 9)[0]), b.tx(ack(0, 0)), "tx -", "state OPEN"])
