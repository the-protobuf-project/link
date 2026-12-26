"""bad_input cases: handler results (7.3), refused best-effort messages (3.6), an ignored progress ACK (6.3)."""

import lk_pkt as P
from gen_bad_app import GOT_RQ, RQ
from gen_bad_lib import A, drop, probe_ack, probe_be, pub
from lk_out import count, got_msg, got_res, publish
from lk_pair import Pair
from lk_wire import unhx

REF = "7.3: handler results OK, BUSY, NO_HANDLER, UNKNOWN_ID, UNSUPPORTED, MALFORMED; another is MALFORMED"


def handler_results(v):
    """A result the handler may not give is answered MALFORMED and counted HANDLER_BAD_RESULT; UNSUPPORTED is allowed."""
    for res in ("TOO_LARGE", "NOT_OPEN", "INVALID_ARGUMENT", "NOT_FOUND", "WOULD_BLOCK", "NO_CODEC"):
        v.case("handler_bad_result_%s_ack" % res.lower(), REF, A,
               [v.run(A, "open"), "on_message -> " + res, A.rx(pub(0, True)), got_msg(1, 32, 1, b"\x01"),
                A.tx(P.ack_final(1, 7, 0)), count(HANDLER_BAD_RESULT=1, REFUSED_MALFORMED=1), "tx -", "on_message -> OK",
                probe_ack(A, 1),
                "state OPEN"])
    v.case("handler_bad_result_be", "7.3, 3.6: a bad handler result, best effort: counted HANDLER_BAD_RESULT and REFUSED_MALFORMED, "
           "nothing sent", A,
           [v.run(A, "open"), "on_message -> TOO_LARGE", A.rx(pub(0)), got_msg(1, 32, 0, b"\x01"),
            count(HANDLER_BAD_RESULT=1, REFUSED_MALFORMED=1), "tx -", "state OPEN"])
    again = P.data(2, P.REQUEST, 1, P.h_request(33, 1, 5000) + b"\x01", True)
    v.case("handler_bad_result_request", "7.3: a bad handler result: MALFORMED, counted; the entry is freed", A,
           [v.run(A, "open"), "on_request -> NOT_FOUND", A.rx(RQ), GOT_RQ, A.tx(P.ack_final(2, 7, 0)),
            count(HANDLER_BAD_RESULT=1, REFUSED_MALFORMED=1), "tx -", "on_request -> OK", A.rx(again), GOT_RQ, A.tx(P.ack_final(2, 0, 1)),
            "tx -", "state OPEN"])
    v.case("handler_unsupported_ack", "7.3, 8.5: UNSUPPORTED is a result a handler may give: answered, not bad", A,
           [v.run(A, "open"), "on_message -> UNSUPPORTED", A.rx(pub(0, True)), got_msg(1, 32, 1, b"\x01"),
            A.tx(P.ack_final(1, 4, 0)), count(REFUSED_UNSUPPORTED=1, REFUSED_MALFORMED=0, HANDLER_BAD_RESULT=0), "tx -", "state OPEN"])
    v.case("handler_unsupported_be", "7.3, 3.6: UNSUPPORTED for best effort: counted, nothing sent", A,
           [v.run(A, "open"), "on_message -> UNSUPPORTED", A.rx(pub(0)), got_msg(1, 32, 0, b"\x01"),
            count(REFUSED_UNSUPPORTED=1, REFUSED_MALFORMED=0, HANDLER_BAD_RESULT=0), "tx -", "state OPEN"])


def handler_malformed(v):
    """7.3: MALFORMED is a result a handler may give: answered MALFORMED, counted REFUSED_MALFORMED, not HANDLER_BAD_RESULT."""
    ref = "7.3, 3.6: the handler returns MALFORMED: "
    v.case("handler_malformed_ack", ref + "final ACK 7, counted REFUSED_MALFORMED only", A,
           [v.run(A, "open"), "on_message -> MALFORMED", A.rx(pub(0, True)), got_msg(1, 32, 1, b"\x01"),
            A.tx(P.ack_final(1, 7, 0)), count(REFUSED_MALFORMED=1, HANDLER_BAD_RESULT=0), "tx -", "on_message -> OK",
            probe_ack(A, 1), "state OPEN"])
    v.case("handler_malformed_be", ref + "best effort: counted, nothing sent", A,
           [v.run(A, "open"), "on_message -> MALFORMED", A.rx(pub(0)), got_msg(1, 32, 0, b"\x01"),
            count(REFUSED_MALFORMED=1, HANDLER_BAD_RESULT=0), "tx -", "state OPEN"])
    again = P.data(2, P.REQUEST, 1, P.h_request(33, 1, 5000) + b"\x01", True)
    v.case("handler_malformed_request", ref + "a REQUEST: final ACK 7, the entry is freed", A,
           [v.run(A, "open"), "on_request -> MALFORMED", A.rx(RQ), GOT_RQ, A.tx(P.ack_final(2, 7, 0)),
            count(REFUSED_MALFORMED=1, HANDLER_BAD_RESULT=0), "tx -", "on_request -> OK", A.rx(again), GOT_RQ,
            A.tx(P.ack_final(2, 0, 1)), count(REFUSED_MALFORMED=1, HANDLER_BAD_RESULT=0), "tx -", "state OPEN"])
    reply = P.split(2, P.REPLY, 0, P.h_reply(1, 0), b"", 20, True)[0]
    v.case("handler_malformed_after_reply", "7.3: reply() accepted, then MALFORMED: ignored, final ACK OK, HANDLER_BAD_RESULT only", A,
           [v.run(A, "open"), "on_request reply status=0 payload=- -> MALFORMED", A.rx(RQ), GOT_RQ,
            A.tx(P.ack_final(2, 0, 0)), A.tx(reply), count(HANDLER_BAD_RESULT=1, REFUSED_MALFORMED=0), "tx -",
            "state OPEN"])
    v.case("handler_bad_result_copy_repeats_ack", "5.2, 7.3: d = 255 copy of a bad handler result: ACK repeated, only STALE_SEQ moves", A,
           [v.run(A, "open"), "on_message -> NOT_FOUND", A.rx(pub(0, True)), got_msg(1, 32, 1, b"\x01"),
            A.tx(P.ack_final(1, 7, 0)), count(HANDLER_BAD_RESULT=1, REFUSED_MALFORMED=1, STALE_SEQ=0), "tx -",
            A.rx(pub(0, True)), A.tx(P.ack_final(1, 7, 0)), "tx -",
            count(HANDLER_BAD_RESULT=1, REFUSED_MALFORMED=1, STALE_SEQ=1), "on_message -> OK", probe_ack(A, 1),
            "state OPEN"])


def best_effort_refusals(v):
    """3.6: a refused best-effort message is counted under the status it would be answered with."""
    s = Pair("s4", names=3, max_message=4)
    drop(v, "too_large_be", "3.6, 5.4 step 7: 5 bytes with max_message 4, best effort: counted, nothing sent", s, "open",
         [pub(0, False, payload=bytes(5))], dict(REFUSED_TOO_LARGE=1), lambda p: probe_be(p, 1))
    s1 = Pair("s1", names=3, rx_slots=1)
    first, other = unhx("13 10 00 00 06 20 AA BB CC"), unhx("11 20 00 00 06 20 AA BB CC")
    v.case("busy_no_free_slot_be", "5.4 step 9, 3.6: a best-effort first fragment with every slot taken is lost and "
           "counted REFUSED_BUSY", s1,
           [v.run(s1, "open"), s1.rx(first), "tx -", s1.rx(other), count(REFUSED_BUSY=1), "tx -",
            s1.rx(unhx("13 10 00 03 DD EE FF")), got_msg(1, 32, 1, unhx("AA BB CC DD EE FF")),
            s1.tx(P.ack_final(1, 0, 0)), "tx -", "state OPEN"])


def progress_ack_ignored(v):
    """6.3: a progress ACK with an offset at or below acked_offset is ignored: nothing is counted (the timer decides)."""
    n = Pair("n", names=3, reliable=0)
    pl = bytes(range(40))
    big = P.split(3, 0, 0, P.h_publish(32), pl, 20, True)
    steps = [v.run(n, "open"), publish(3, 32, 1, pl), [n.tx(x) for x in big], "tx -", n.rx(P.ack_progress(3, 0, 14)),
             "tx -"]
    for off in (14, 10, 14):
        steps += [n.rx(P.ack_progress(3, 0, off)), count(UNSOLICITED_ACK=0, BAD_ACK=0, STALE_SEQ=0), "tx -"]
    v.case("progress_ack_not_advancing_ignored", "6.3 row 'ignore': offset <= acked_offset: no action, nothing counted", n,
           steps + [n.rx(P.ack_progress(3, 0, 30)), "tx -", n.rx(P.ack_final(3, 0, 0)), got_res(0, 0), "tx -",
                    "state OPEN"])
