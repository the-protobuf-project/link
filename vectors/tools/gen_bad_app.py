"""bad_input cases: application answers, call and slot tables, ACKs that match nothing, SETUP errors."""

import lk_pkt as P
from gen_bad_lib import A, pub
from lk_out import count, got_msg, got_res, publish
from lk_pair import Pair
from lk_wire import unhx

B = unhx
RQ = P.data(2, P.REQUEST, 0, P.h_request(33, 1, 5000) + b"\x01", True)
GOT_RQ = "got request ch=2 id=33 call=1 deadline=5000 payload=01"
OPEN = "state OPEN"


def handlers(v):
    """The delivery call answers NO_HANDLER, BUSY or UNKNOWN_ID; HANDLER_BAD_RESULT; the call table."""
    for res, st in (("NO_HANDLER", 6), ("BUSY", 1), ("UNKNOWN_ID", 3)):
        cnt = count(**{"REFUSED_" + res: 1})
        v.case("handler_%s_ack" % res.lower(), "5.4 completion: the return value of the delivery is the answer", A,
               [v.run(A, "open"), "on_message -> " + res, A.rx(pub(0, True)), got_msg(1, 32, 1, b"\x01"),
                A.tx(P.ack_final(1, st, 0)), cnt, "tx -", OPEN])
        v.case("handler_%s_be" % res.lower(), "3.6: counted under the status, nothing sent for best effort", A,
               [v.run(A, "open"), "on_message -> " + res, A.rx(pub(0)), got_msg(1, 32, 0, b"\x01"), cnt, "tx -", OPEN])
    v.case("handler_request_no_handler", "7.3: a REQUEST whose handler refuses is answered, the entry is freed", A,
           [v.run(A, "open"), "on_request -> NO_HANDLER", A.rx(RQ), GOT_RQ, A.tx(P.ack_final(2, 6, 0)),
            count(REFUSED_NO_HANDLER=1), "tx -", OPEN])
    reply = P.split(2, P.REPLY, 0, P.h_reply(1, 0), b"", 20, True)[0]
    v.case("handler_bad_result_after_reply", "7.3, 14.5: reply() accepted, then a result other than OK is ignored", A,
           [v.run(A, "open"), "on_request reply status=0 payload=- -> BUSY", A.rx(RQ), GOT_RQ,
            A.tx(P.ack_final(2, 0, 0)), A.tx(reply), count(HANDLER_BAD_RESULT=1, REFUSED_BUSY=0, REFUSED_MALFORMED=0),
            "tx -", OPEN])
    c1 = Pair("c1", names=3, max_calls=1)
    rq2 = P.data(2, P.REQUEST, 1, P.h_request(33, 2, 5000) + b"\x01", True)
    v.case("callee_table_full_busy", "5.4 step 8: no free callee entry is BUSY", c1,
           [v.run(c1, "open"), c1.rx(RQ), GOT_RQ, c1.tx(P.ack_final(2, 0, 0)), c1.rx(rq2), count(REFUSED_BUSY=1),
            c1.tx(P.ack_final(2, 1, 1)), "tx -", OPEN])
    dup = P.data(2, P.REQUEST, 1, P.h_request(33, 1, 5000) + b"\x01", True)
    v.case("duplicate_call_id_malformed", "5.4 step 8: a call_id already open on this side is MALFORMED", A,
           [v.run(A, "open"), A.rx(RQ), GOT_RQ, A.tx(P.ack_final(2, 0, 0)), A.rx(dup), count(REFUSED_MALFORMED=1),
            A.tx(P.ack_final(2, 7, 1)), "tx -", OPEN])


def slots(v):
    """BUSY for a missing reassembly slot, and the reassembly timeout of 6.2."""
    f1, cont, rest = (B("13 10 00 00 06 20 AA BB CC"), B("13 10 00 03 DD EE FF"), B("13 10 00 05 EE FF"))
    s1 = Pair("s1", names=3, rx_slots=1)
    other = B("13 20 00 00 06 20 AA BB CC")
    v.case("busy_no_free_slot", "5.4 step 9: every pool slot is taken; the first fragment is answered BUSY", s1,
           [v.run(s1, "open"), s1.rx(f1), "tx -", s1.rx(other), count(REFUSED_BUSY=1), s1.tx(P.ack_final(2, 1, 0)),
            "tx -", s1.rx(cont), got_msg(1, 32, 1, B("AA BB CC DD EE FF")), s1.tx(P.ack_final(1, 0, 0)), "tx -", OPEN])
    v.case("busy_continuation_without_slot", "6.2: a continuation with no slot is BUSY; later ones repeat it", A,
           [v.run(A, "open"), A.rx(cont), count(REFUSED_BUSY=1), A.tx(P.ack_final(1, 1, 0)), "tx -", A.rx(rest),
            A.tx(P.ack_final(1, 1, 0)), "tx -", count(STALE_SEQ=1, REFUSED_BUSY=1), OPEN])
    v.case("reassembly_timeout_frees_slot", "6.2: after 3000 ms without a fragment the slot is gone: BUSY", A,
           [v.run(A, "open"), A.rx(f1), "now 3000", A.rx(cont), count(REFUSED_BUSY=1), A.tx(P.ack_final(1, 1, 0)),
            "tx -", OPEN])
    v.case("reassembly_timeout_not_yet", "6.2, 1: at 2999 ms the slot is still there", A,
           [v.run(A, "open"), A.rx(f1), "now 2999", A.rx(cont), got_msg(1, 32, 1, B("AA BB CC DD EE FF")),
            A.tx(P.ack_final(1, 0, 0)), "tx -", OPEN])
    v.case("reassembly_timeout_restarts", "6.2: every fragment of the message restarts the 3000 ms", A,
           [v.run(A, "open"), A.rx(f1), "now 2000", A.rx(B("13 10 00 03 DD")), "now 4000", A.rx(B("13 10 00 04 EE FF")),
            got_msg(1, 32, 1, B("AA BB CC DD EE FF")), A.tx(P.ack_final(1, 0, 0)), "tx -", OPEN])


def acks(v):
    """UNSOLICITED_ACK and BAD_ACK at the sender."""
    n = Pair("n", names=3, reliable=0)
    one = P.data(1, 0, 0, P.h_publish(32) + b"\x01", True)
    pub17 = P.split(1, 0, 0, P.h_publish(32), bytes(range(17)), 20, True)
    big = P.split(3, 0, 0, P.h_publish(32), bytes(range(40)), 20, True)
    fin = A.rx(P.ack_final(1, 0, 0))
    v.case("unsolicited_ack_none_in_flight", "6.3: a final ACK that matches nothing", A,
           [v.run(A, "open"), A.rx(P.ack_final(1, 0, 0)), count(UNSOLICITED_ACK=1), "tx -", OPEN])
    v.case("unsolicited_ack_other_seq", "6.3: ACKs are matched by channel and seq; the message stays in flight", A,
           [v.run(A, "open"), publish(1, 32, 1, b"\x01"), A.tx(one), A.rx(P.ack_final(1, 0, 5)),
            count(UNSOLICITED_ACK=1), "tx -", fin, got_res(0, 0), "tx -", OPEN])
    v.case("unsolicited_ack_repeat", "6.3: a second copy of the final ACK matches nothing", A,
           [v.run(A, "open"), publish(1, 32, 1, b"\x01"), A.tx(one), fin, got_res(0, 0), fin,
            count(UNSOLICITED_ACK=1), "tx -", OPEN])
    v.case("unsolicited_progress_ack_both_reliable", "6.3: a progress ACK when both sides are RELIABLE", A,
           [v.run(A, "open"), publish(1, 32, 1, bytes(range(17))), A.tx(pub17[0]), A.rx(P.ack_progress(1, 0, 14)),
            count(UNSOLICITED_ACK=1), A.tx(pub17[1]), "tx -", fin, got_res(0, 0), "tx -", OPEN])
    v.case("unsolicited_progress_ack_whole_message", "6.3: a progress ACK for a message that is not fragmented", n,
           [v.run(n, "open"), publish(1, 32, 1, b"\x01"), n.tx(one), n.rx(P.ack_progress(1, 0, 14)),
            count(UNSOLICITED_ACK=1), "tx -", n.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "tx -", OPEN])
    v.case("unsolicited_progress_ack_other_seq", "6.3: a progress ACK with another seq", n,
           [v.run(n, "open"), publish(1, 32, 1, bytes(range(17))), n.tx(pub17[0]), n.tx(pub17[1]),
            n.rx(P.ack_progress(1, 5, 14)), count(UNSOLICITED_ACK=1), "tx -", n.rx(P.ack_final(1, 0, 0)),
            got_res(0, 0), "tx -", OPEN])
    v.case("bad_ack_beyond_sent_or_total", "6.3: offset above sent_end, or at total_len, is BAD_ACK", n,
           [v.run(n, "open"), publish(3, 32, 1, bytes(range(40))), [n.tx(x) for x in big], "tx -",
            n.rx(P.ack_progress(3, 0, 41)), count(BAD_ACK=1), "tx -", n.rx(P.ack_progress(3, 0, 40)),
            count(BAD_ACK=2), "tx -", n.rx(P.ack_final(3, 0, 0)), got_res(0, 0), "tx -", OPEN])
    w1 = Pair("w1", names=3, reliable=0, peer=dict(frag_window=1))
    v.case("bad_ack_above_sent_end_window_1", "6.1, 6.3: window 1: one fragment out; an offset beyond it is BAD_ACK", w1,
           [v.run(w1, "open"), publish(3, 32, 1, bytes(range(40))), w1.tx(big[0]), "tx -", w1.rx(P.ack_progress(3, 0, 20)),
            count(BAD_ACK=1), "tx -", w1.rx(P.ack_progress(3, 0, 14)), w1.tx(big[1]), "tx -", OPEN])
