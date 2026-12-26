"""Cancel and deadline of the caller (spec 6.7, 7.4, 14.4): every caller state, no slot, WOULD_BLOCK, crossing."""

import lk_pkt as P
from gen_call_caller import inflight
from gen_call_lib import PL, ack, caller, cnl, handshake, rep, req
from lk_out import call, got_res, publish

GOT_CANCELLED = got_res(1, 1)
GOT_EXPIRED = got_res(1, 4)
HELD = P.data(1, P.PUBLISH, 0, P.h_publish(32) + b"\x01", True)  # an acknowledged PUBLISH that holds the scheduler


def in_each_state(v):
    """cancel() while the REQUEST waits for its ACK (Issued), after it (Waiting), twice, and for unknown calls."""
    a = caller()
    v.case("cancel_issued_request_acked_ok", "7.4: cancel in Issued; the CANCEL goes when the REQUEST has ACK OK", a,
           [inflight(v, a), "cancel call=1 -> OK", GOT_CANCELLED, "tx -", a.rx(ack()), a.tx(cnl()), "tx -",
            a.rx(ack(0, 1)), "tx -", call(2, 33, 5000, PL, "OK call=2"), a.tx(req(seq=2, call=2)[0]),
            "state OPEN"])
    for name, st in (("busy", 1), ("unknown_id", 3), ("unsupported", 4)):
        v.case("cancel_issued_request_%s_no_cancel" % name, "14.4 Cancelling: REQUEST final ACK not OK, no resend, "
               "no CANCEL", a,
               [inflight(v, a), "cancel call=1 -> OK", GOT_CANCELLED, a.rx(ack(st, 0)), "now 100", "tx -",
                "now 5000", "tx -", "state OPEN"])
    v.case("cancel_waiting", "7.4: cancel in Waiting; the CANCEL is the next packet", a,
           [inflight(v, a), a.rx(ack()), "cancel call=1 -> OK", GOT_CANCELLED, a.tx(cnl()), "tx -",
            a.rx(ack(0, 1)), "tx -", "state OPEN"])
    v.case("cancel_twice_returns_ok", "7.4: cancel() in Cancelling returns OK and does nothing; then no such call", a,
           [inflight(v, a), a.rx(ack()), "cancel call=1 -> OK", GOT_CANCELLED, "cancel call=1 -> OK", a.tx(cnl()),
            "cancel call=1 -> OK", "tx -", a.rx(ack(0, 1)), "cancel call=1 -> NOT_FOUND", "tx -"])
    v.case("cancel_unknown_call", "7.4: cancel() on a call that never existed: no such call", a,
           [handshake(v, a), "cancel call=7 -> NOT_FOUND", "tx -"])
    v.case("cancel_completed_call", "7.4: cancel() on a completed call: no such call", a,
           [inflight(v, a), a.rx(ack()), a.rx(rep()[0]), got_res(1, 0, PL), a.tx(ack()),
            "cancel call=1 -> NOT_FOUND", "tx -"])


def queued_and_busywait(v):
    """cancel and deadline while the REQUEST is still queued or waits for a BUSY resend (14.4)."""
    a = caller("a_c1", max_calls=1)
    held = [handshake(v, a), a.rx(HELD), "got message ch=1 id=32 ack=1 payload=01", call(2, 33, 50, PL)]
    first = [publish(2, 32, 1, b"\x05"), a.tx(P.data(2, P.PUBLISH, 0, P.h_publish(32) + b"\x05", True)), a.rx(ack(0, 0, 2)),
             got_res(0, 0)]
    held2 = [handshake(v, a), first, a.rx(HELD), "got message ch=1 id=32 ack=1 payload=01", call(2, 33, 50, PL)]
    v.case("cancel_request_still_queued", "14.4, 5.2: cancel before the REQUEST is taken: dropped, entry freed, no CANCEL; "
           "its seq 0 is given back", a,
           held + ["cancel call=1 -> OK", GOT_CANCELLED, a.tx(ack(0, 0, 1)), "tx -", "now 100", "tx -",
                   call(2, 33, 5000, PL, "OK call=2"), a.tx(req(seq=0, call=2)[0]), "state OPEN"])
    v.case("deadline_request_still_queued", "14.4, 5.2: deadline before the REQUEST is taken: dropped, entry freed, no CANCEL; "
           "its seq 0 is given back", a,
           held + ["now 49", "state OPEN", "now 50", GOT_EXPIRED, "count CALLS_EXPIRED=1",
                   a.tx(ack(0, 0, 1)), "tx -", call(2, 33, 5000, PL, "OK call=2"), a.tx(req(seq=0, call=2, dl=5000)[0])])
    v.case("cancel_request_still_queued_seq_1", "5.2: seq 0 was used: the REQUEST cancelled while queued would carry 1; "
           "the next acknowledged message carries 1", a,
           held2 + ["cancel call=1 -> OK", GOT_CANCELLED, a.tx(ack(0, 0, 1)), "tx -",
                    publish(2, 32, 1, b"\x06"), a.tx(P.data(2, P.PUBLISH, 1, P.h_publish(32) + b"\x06", True)), "state OPEN"])
    v.case("deadline_request_still_queued_seq_1", "5.2: the same after a deadline expiry: the next REQUEST carries seq 1", a,
           held2 + ["now 50", GOT_EXPIRED, a.tx(ack(0, 0, 1)), "tx -", call(2, 33, 5000, PL, "OK call=2"),
                    a.tx(req(seq=1, call=2, dl=5000)[0]), "state OPEN"])
    b = caller("a_c1b", max_calls=1)
    busy = [inflight(v, b, 80), b.rx(ack(1, 0))]
    v.case("cancel_while_busy_resend_waits", "14.4: cancel while the REQUEST waits for a BUSY resend: freed, nothing sent",
           b, busy + ["now 50", "cancel call=1 -> OK", GOT_CANCELLED, "now 100", "tx -", "now 5000", "tx -",
                      call(2, 33, 5000, PL, "OK call=2"), b.tx(req(seq=1, call=2)[0]), "state OPEN"])
    v.case("deadline_while_busy_resend_waits", "14.4: deadline (80 ms) before the BUSY resend (100 ms): freed, nothing sent",
           b, busy + ["now 79", "tx -", "now 80", GOT_EXPIRED, "count CALLS_EXPIRED=1", "now 100", "tx -", "now 5000", "tx -",
                      call(2, 33, 5000, PL, "OK call=2"), b.tx(req(seq=1, call=2)[0]), "state OPEN"])
    nxt = [publish(2, 32, 1, b"\x06"), b.tx(P.data(2, P.PUBLISH, 1, P.h_publish(32) + b"\x06", True)), "state OPEN"]
    v.case("cancel_while_busy_resend_waits_next_seq", "6.6, 7.4: the BUSY consumed seq 0; dropping the REQUEST changes no "
           "seq: the next message carries 1", b, busy + ["now 50", "cancel call=1 -> OK", GOT_CANCELLED, "now 100", "tx -", nxt])
    v.case("deadline_while_busy_resend_waits_next_seq", "6.6, 7.4: the same after the deadline: the next message carries 1",
           b, busy + ["now 80", GOT_EXPIRED, "count CALLS_EXPIRED=1", "now 100", "tx -", nxt])


def cancelling_deadline(v):
    """3.6, 7.4: the deadline of a call that the application already cancelled (Cancelling) does nothing: no completion,
    no second CANCEL, no CALLS_EXPIRED."""
    a, ref = caller(), "3.6, 7.4: deadline of a Cancelling call: nothing, not counted: "
    v.case("deadline_in_cancelling_after_cancel_taken", ref + "CANCEL taken", a,
           [inflight(v, a, 1000), a.rx(ack()), "now 300", "cancel call=1 -> OK", GOT_CANCELLED, a.tx(cnl()), "now 999", "tx -",
            "now 1000", "tx -", "count CALLS_EXPIRED=0", "now 1100", a.rx(ack(0, 1)), "tx -", "count CALLS_EXPIRED=0",
            "state OPEN"])
    v.case("deadline_in_cancelling_cancel_waits", ref + "CANCEL waits for the REQUEST's ACK", a,
           [inflight(v, a, 1000), "now 300", "cancel call=1 -> OK", GOT_CANCELLED, "now 1000", "tx -", "count CALLS_EXPIRED=0",
            "now 1100", a.rx(ack()), a.tx(cnl()), "tx -", "count CALLS_EXPIRED=0", a.rx(ack(0, 1)), "tx -", "state OPEN"])
    v.case("deadline_in_cancelling_still_blocks", ref + "the channel stays blocked", a,
           [inflight(v, a, 1000), a.rx(ack()), "cancel call=1 -> OK", GOT_CANCELLED, a.tx(cnl()), "now 1000",
            publish(2, 32, 1, b"\x01", "WOULD_BLOCK"), "count CALLS_EXPIRED=0", a.rx(ack(0, 1)), "got event CAN_SEND",
            "state OPEN"])


def deadlines(v):
    """DEADLINE_EXCEEDED then CANCEL (7.4): REQUEST acknowledged or not, a late REPLY."""
    a = caller()
    v.case("deadline_waiting_then_cancel", "7.4: deadline in Waiting: DEADLINE_EXCEEDED, then the CANCEL", a,
           [inflight(v, a, 1000), a.rx(ack()), "now 999", "tx -", "now 1000", GOT_EXPIRED, "count CALLS_EXPIRED=1",
            a.tx(cnl()), "tx -", a.rx(ack(0, 1)), "tx -", "state OPEN"])
    v.case("deadline_issued_cancel_after_ack", "14.4: deadline in Issued: the CANCEL waits for the REQUEST's ACK OK", a,
           [inflight(v, a, 1000), "now 1000", GOT_EXPIRED, "tx -", "now 1100", a.rx(ack()), a.tx(cnl()), "tx -",
            a.rx(ack(0, 1)), "state OPEN"])
    v.case("deadline_late_reply_answered_ok", "15 reply lost: the late REPLY is dropped and answered OK", a,
           [inflight(v, a, 1000), a.rx(ack()), "now 1000", GOT_EXPIRED, a.tx(cnl()), a.rx(rep()[0]), a.tx(ack()),
            "tx -", a.rx(ack(0, 1)), "tx -", "state OPEN"])
    v.case("cancel_reply_crosses_cancel", "7.4: a REPLY that crossed the CANCEL is dropped and answered OK", a,
           [inflight(v, a), a.rx(ack()), "cancel call=1 -> OK", GOT_CANCELLED, a.tx(cnl()), a.rx(rep()[0]),
            a.tx(ack()), "tx -", a.rx(ack(0, 1)), "tx -", "state OPEN"])
    v.case("cancel_final_ack_busy_resent", "14.4: CANCEL final ACK BUSY: sent again after 100 ms as a new message", a,
           [inflight(v, a), a.rx(ack()), "cancel call=1 -> OK", GOT_CANCELLED, a.tx(cnl()), a.rx(ack(1, 1)),
            "now 99", "tx -", "now 100", a.tx(cnl(seq=2)), a.rx(ack(0, 2)), "tx -", "state OPEN"])


def blocking(v):
    """No transmit slot for a CANCEL (6.7), and WOULD_BLOCK on the channel until it is taken (7.4)."""
    a = caller("a_t1", tx_slots=1)
    v.case("cancel_needs_no_slot", "6.7, 7.4: every transmit slot and channel 3 are busy; the CANCEL is built anyway", a,
           [inflight(v, a), a.rx(ack()), publish(3, 32, 1, b"\x01"), a.tx(P.data(3, P.PUBLISH, 0, P.h_publish(32) + b"\x01", True)),
            publish(1, 32, 1, b"\x01", "WOULD_BLOCK"), "cancel call=1 -> OK", GOT_CANCELLED, a.tx(cnl()), "tx -",
            "state OPEN"])
    b = caller()
    pub, blocked = publish(2, 32, 1, b"\x01"), publish(2, 32, 1, b"\x01", "WOULD_BLOCK")
    p2 = P.data(2, P.PUBLISH, 2, P.h_publish(32) + b"\x01", True)
    v.case("cancel_would_block_until_final_ack", "6.7, 7.4: after cancel() acknowledged sends are WOULD_BLOCK until the CANCEL's "
           "final ACK, taken or not", b,
           [inflight(v, b), b.rx(ack()), "cancel call=1 -> OK", GOT_CANCELLED, blocked,
            call(2, 33, 5000, PL, "WOULD_BLOCK"), b.tx(cnl()), blocked, publish(3, 32, 1, b"\x01"),
            b.tx(P.data(3, P.PUBLISH, 0, P.h_publish(32) + b"\x01", True)), b.rx(ack(0, 1)), "got event CAN_SEND", pub, b.tx(p2),
            "state OPEN"])
    v.case("deadline_would_block_until_final_ack", "6.7, 7.4: the same after a deadline expiry", b,
           [inflight(v, b, 1000), b.rx(ack()), "now 1000", GOT_EXPIRED, blocked, b.tx(cnl()), blocked,
            b.rx(ack(0, 1)), "got event CAN_SEND", pub, b.tx(p2), "state OPEN"])
    v.case("cancel_busy_wait_would_block", "6.7, 7.4: the CANCEL in BusyWait (its final ACK was BUSY) still blocks the channel", b,
           [inflight(v, b), b.rx(ack()), "cancel call=1 -> OK", GOT_CANCELLED, b.tx(cnl()), b.rx(ack(1, 1)), blocked, "now 100",
            b.tx(cnl(seq=2)), blocked, b.rx(ack(0, 2)), "got event CAN_SEND", pub, b.tx(P.data(2, P.PUBLISH, 3, P.h_publish(32) + b"\x01", True)),
            "state OPEN"])
    v.case("cancel_entry_freed_without_cancel_unblocks", "6.7, 7.4: the REQUEST's final ACK is not OK: the entry is freed, no CANCEL, "
           "the block ends", b,
           [inflight(v, b), "cancel call=1 -> OK", GOT_CANCELLED, blocked, b.rx(ack(4, 0)), "got event CAN_SEND", "tx -",
            publish(2, 32, 1, b"\x01"), b.tx(P.data(2, P.PUBLISH, 1, P.h_publish(32) + b"\x01", True)), "state OPEN"])
