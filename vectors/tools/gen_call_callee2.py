"""Calls as the callee, part 2 (spec 5.4, 7.3, 14.5): handler results, tables, duplicate call_id, WOULD_BLOCK, BUSY."""

from gen_call_callee import got
from gen_call_lib import ack, callee, handshake, rep, req
from gen_rel_vec import refused
from lk_out import count

# Results of the handler that 7.3 allows and the final ACK they give; results it does not allow give MALFORMED (7).
ALLOWED = [("busy", "BUSY", 1), ("no_handler", "NO_HANDLER", 6), ("unknown_id", "UNKNOWN_ID", 3),
           ("unsupported", "UNSUPPORTED", 4), ("malformed", "MALFORMED", 7)]
NOT_ALLOWED = ["WOULD_BLOCK", "NOT_OPEN", "TOO_LARGE", "NO_CODEC", "NOT_FOUND"]


def handler_results(v):
    """7.3: the results a handler may give become final ACKs and free the entry; any other one is MALFORMED."""
    b = callee()
    again = [b.rx(req(seq=1)[0]), got(), b.tx(ack(0, 1))]  # the same call_id is free again
    for name, res, st in ALLOWED:
        v.case("callee_handler_result_" + name, "7.3: the handler returns %s: final ACK %d, entry freed" % (res, st), b,
               [handshake(v, b, True), "on_request -> " + res, b.rx(req()[0]), got(), b.tx(ack(st, 0)), "tx -",
                "on_request -> OK", again, "count HANDLER_BAD_RESULT=0", refused(**{res: 1}), "state OPEN"])
    for res in NOT_ALLOWED:
        v.case("callee_handler_result_not_allowed_" + res.lower(), "7.3: the result %s is not allowed: MALFORMED, "
               "HANDLER_BAD_RESULT and REFUSED_MALFORMED" % res, b,
               [handshake(v, b, True), "on_request -> " + res, b.rx(req()[0]), got(), b.tx(ack(7, 0)), "tx -",
                "count HANDLER_BAD_RESULT=1", refused(MALFORMED=1), "on_request -> OK", again, "state OPEN"])


def duplicate_call_id(v):
    """5.4 step 8: a call_id that is open (Reserved, Handling, Replying) is MALFORMED; the first call is untouched."""
    b = callee()
    first = [handshake(v, b, True), b.rx(req()[0]), got(), b.tx(ack())]
    dup = [b.rx(req(seq=1, pl=b"\x01")[0]), b.tx(ack(7, 1)), "tx -", count(REFUSED_MALFORMED=1)]
    v.case("callee_duplicate_call_id_handling", "5.4: call_id 1 is in Handling: the second REQUEST is MALFORMED", b,
           first + dup + ["reply call=1 status=0 payload=08D00F -> OK", b.tx(rep()[0]), b.rx(ack()), "state OPEN"])
    v.case("callee_duplicate_call_id_replying", "5.4: call_id 1 is in Replying: the second REQUEST is MALFORMED", b,
           first + ["reply call=1 status=0 payload=08D00F -> OK", b.tx(rep()[0])] + dup + [b.rx(ack()), "state OPEN"])
    pl = bytes(range(20))
    fr = req(pl=pl)
    v.case("callee_duplicate_call_id_reserved", "5.4: call_id 1 is reserved by a first fragment: a REQUEST on channel 3 is "
           "MALFORMED", b,
           [handshake(v, b, True), b.rx(fr[0]), "tx -", b.rx(req(seq=0, ch=3, pl=b"\x01")[0]), b.tx(ack(7, 0, 3)), "tx -", count(REFUSED_MALFORMED=1),
            b.rx(fr[1]), got(1, 5000, pl), b.tx(ack()), "state OPEN"])


def full_table(v):
    """The table of served calls (default 4, here 2): a third REQUEST is BUSY; a REPLY with its ACK frees an entry."""
    b = callee("b_c2", max_calls=2)
    steps = [handshake(v, b, True)]
    for n in (1, 2):
        steps += [b.rx(req(seq=n - 1, call=n)[0]), got(n), b.tx(ack(0, n - 1))]
    steps += [b.rx(req(seq=2, call=3)[0]), b.tx(ack(1, 2)), "tx -", refused(BUSY=1),
              "reply call=1 status=0 payload=08D00F -> OK", b.tx(rep()[0]), b.rx(ack()),
              b.rx(req(seq=3, call=4)[0]), got(4), b.tx(ack(0, 3)), "tx -", "state OPEN"]
    v.case("callee_table_full_busy", "5.4 step 8: no free entry: BUSY; freed again by the REPLY's final ACK", b, steps)


def reply_limits(v):
    """reply() with an acknowledged message in flight is WOULD_BLOCK (14.5); a REPLY's BUSY or other final ACK (6.6)."""
    b = callee()
    two = [handshake(v, b, True), b.rx(req(seq=0, call=1)[0]), got(1), b.tx(ack(0, 0)),
           b.rx(req(seq=1, call=2)[0]), got(2), b.tx(ack(0, 1))]
    v.case("callee_reply_would_block", "14.5: the channel holds the REPLY of call 1: reply() for call 2 is WOULD_BLOCK", b,
           two + ["reply call=1 status=0 payload=08D00F -> OK", b.tx(rep(call=1)[0]),
                  "reply call=2 status=0 payload=08D00F -> WOULD_BLOCK", "tx -", b.rx(ack()), "got event CAN_SEND",
                  "reply call=2 status=0 payload=08D00F -> OK", b.tx(rep(seq=1, call=2)[0]), b.rx(ack(0, 1)), "tx -"])
    r = rep()[0]
    v.case("callee_reply_busy_sent_again", "14.5, 6.6: REPLY final ACK BUSY: sent again after 100 ms with the next seq", b,
           [handshake(v, b, True), b.rx(req()[0]), got(), b.tx(ack()), "now 50", "reply call=1 status=0 payload=08D00F -> OK",
            b.tx(r), b.rx(ack(1, 0)), "now 149", "tx -", "now 150", b.tx(rep(seq=1)[0]), b.rx(ack(0, 1)), "tx -",
            "reply call=1 status=0 payload=- -> NOT_FOUND", "state OPEN"])
    v.case("callee_reply_other_final_ack_frees", "14.5: REPLY final ACK UNSUPPORTED: no resend, entry freed", b,
           [handshake(v, b, True), b.rx(req()[0]), got(), b.tx(ack()), "reply call=1 status=0 payload=08D00F -> OK",
            b.tx(r), b.rx(ack(4, 0)), "now 5000", "tx -", "reply call=1 status=0 payload=- -> NOT_FOUND",
            b.rx(req(seq=1)[0]), got(), b.tx(ack(0, 1))])


def reply_order(v):
    """6.7: reply() rejects locally in this order: invalid argument (status above 16), NOT_FOUND, TOO_LARGE, WOULD_BLOCK."""
    b, inv = callee(), "reply call=%d status=%d payload=- -> INVALID_ARGUMENT"
    v.case("callee_reply_invalid_argument_first", "6.7: a status above 16 is INVALID_ARGUMENT before NOT_FOUND and NOT_OPEN; "
           "the call stays in Handling", b,
           [handshake(v, b, True), b.rx(req()[0]), got(), b.tx(ack()), inv % (4, 17), inv % (1, 255), "tx -",
            "reply call=1 status=16 payload=- -> OK", b.tx(rep(st=16, pl=b"")[0]), b.rx(ack()), "tx -",
            b.rx(req(seq=1, call=2)[0]), got(2), b.tx(ack(0, 1)), "down", "got event SESSION_LOST arg=TRANSPORT_DOWN",
            "state CLOSED", inv % (2, 17), "tx -"])
    p, big = callee("b_m32", peer=dict(max_message=32)), "payload=" + bytes(range(33)).hex().upper()
    v.case("callee_reply_not_found_before_too_large_would_block", "6.7: NOT_FOUND before TOO_LARGE and WOULD_BLOCK, "
           "TOO_LARGE before WOULD_BLOCK; no flag", p,
           [handshake(v, p, True), p.rx(req(seq=0, call=1)[0]), got(1), p.tx(ack(0, 0)), p.rx(req(seq=1, call=2)[0]),
            got(2), p.tx(ack(0, 1)), "reply call=7 status=0 %s -> NOT_FOUND" % big,
            "reply call=1 status=0 %s -> TOO_LARGE" % big, "reply call=1 status=0 payload=08D00F -> OK", p.tx(rep()[0]),
            "reply call=7 status=0 payload=08D00F -> NOT_FOUND", "reply call=2 status=0 %s -> TOO_LARGE" % big,
            "tx -", p.rx(ack()), "tx -", "state OPEN"])

