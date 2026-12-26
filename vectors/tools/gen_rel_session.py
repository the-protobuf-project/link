"""Session rules seen from the application, for reliability.linkvec: CAN_SEND (6.7), PING and CLOSE (8.5), session loss (8.7)."""

import copy
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, got_res, pair, pub, sent  # noqa: E402

PING = P.data(0, P.PING, 1, b"", True)
CLOSE = P.data(0, P.CLOSE, 0, b"\x00")
BLOCKED = "publish ch=1 id=32 ack=1 payload=02 -> WOULD_BLOCK"
ACK0 = P.ack_final(0, 0, 0)


def can_send(v):
    """CAN_SEND (6.7): one flag set by WOULD_BLOCK; one event, after the completion; a session loss clears the flag."""
    a, b = pair("A"), pair("A", nonce=0x11223399)
    v.case("can_send_once_after_completion", "6.7: two WOULD_BLOCK, one event, after the completion; later frees give none", a,
           [v.run(a, "open"), sent(a, 0), BLOCKED, BLOCKED, a.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "got event CAN_SEND",
            sent(a, 1, payload=b"\x02"), a.rx(P.ack_final(1, 0, 1)), got_res(0, 0),
            "publish ch=1 id=32 ack=0 payload=03 -> OK", a.tx(pub(0, False, payload=b"\x03")), "tx -"])
    v.case("can_send_not_without_would_block", "6.7: a slot or a channel that becomes free gives no event when no send returned "
           "WOULD_BLOCK", a, [v.run(a, "open"), sent(a, 0), a.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "tx -"])
    v.case("can_send_cleared_by_session_loss", "6.7, 8.7: a session loss clears the flag without the event; none in the next session",
           a, [v.run(a, "open"), sent(a, 0), BLOCKED, "down", got_res(0, 14), "got event SESSION_LOST arg=TRANSPORT_DOWN",
               "state CLOSED", v.run(b, "open"), sent(b, 0), b.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "tx -"])


def ping(v):
    """PING and SETUP are acknowledged messages of channel 0, one in flight at a time (8.5): WOULD_BLOCK, then CAN_SEND."""
    a = pair("A")
    v.case("ping_would_block_while_setup_in_flight", "8.5, 6.7: own SETUP in flight: a ping is WOULD_BLOCK; its ACK gives CAN_SEND, "
           "no completion", a,
           [v.run(a, "estab"), "ping -> WOULD_BLOCK", a.rx(ACK0), "got event CAN_SEND", "state ESTABLISHED", "ping -> OK",
            a.tx(PING), a.rx(P.ack_final(0, 0, 1)), got_res(0, 0), "tx -"])
    v.case("ping_would_block_while_ping_in_flight", "8.5, 6.7: a ping while another PING is in flight is WOULD_BLOCK", a,
           [v.run(a, "open"), "ping -> OK", a.tx(PING), "ping -> WOULD_BLOCK", "tx -", a.rx(P.ack_final(0, 0, 1)), got_res(0, 0),
            "got event CAN_SEND", "ping -> OK", a.tx(P.data(0, P.PING, 2, b"", True)), "tx -"])


def lost(v):
    """Session loss and local close (8.5, 8.7): which causes report SESSION_LOST, completions first, the new HELLO."""
    a = pair("A")
    q = copy.copy(a)
    q.nonce = 0x11223355
    v.case("session_lost_setup_in_flight_no_completion", "8.5, 8.7: a SETUP in flight has no completion callback when the session "
           "is lost", a, [v.run(a, "estab"), "down", "got event SESSION_LOST arg=TRANSPORT_DOWN", "state CLOSED", "tx -"])
    v.case("session_lost_close_received", "8.7, 8.2: CLOSE received: UNAVAILABLE, then SESSION_LOST; the HELLO of the new attempt has "
           "a new nonce and echo 0", a,
           [v.run(a, "open"), "nonce 11223355", sent(a, 0), a.rx(CLOSE), got_res(0, 14),
            "got event SESSION_LOST arg=CLOSE_RECEIVED", "state HELLO", q.tx(q.hello_me(0, 0)), "tx -", "deadline 500"])
    v.case("close_in_closed_does_nothing", "8.5: close() returns OK in CLOSED and sends nothing", a,
           ["close reason=0 -> OK", "tx -", "state CLOSED"])
    v.case("close_in_hello_closes", "8.5, 8.7: in HELLO the state becomes CLOSED at once; nothing is sent or reported", a,
           [v.run(a, "hello"), "close reason=0 -> OK", "state CLOSED", "tx -", "deadline -"])
    v.case("down_in_hello_reports_nothing", "8.7: leaving HELLO for CLOSED reports no SESSION_LOST and counts no loss", a,
           [v.run(a, "hello"), "down", "state CLOSED", "tx -", "deadline -"])
    v.case("close_twice_one_close_sent", "8.5: close() in OPEN queues one CLOSE; a second close() returns OK and adds none", a,
           [v.run(a, "open"), "close reason=0 -> OK", "state CLOSED", "close reason=0 -> OK", a.tx(CLOSE), "tx -", "state CLOSED"],
           SESSIONS_LOST=1)
    v.case("close_in_established_queues_close", "8.5: close(1) in ESTABLISHED: the CLOSE with reason 1 is the next packet", a,
           [v.run(a, "estab"), "close reason=1 -> OK", "state CLOSED", a.tx(P.data(0, P.CLOSE, 0, b"\x01")), "tx -"],
           SESSIONS_LOST=1)
