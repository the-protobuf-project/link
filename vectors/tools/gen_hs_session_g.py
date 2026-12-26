"""Session vectors, part g: a best-effort publish in flight gets no completion at a session loss (spec 8.7); an acknowledged
publish in flight on another channel does."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, count, got_res, publish  # noqa: E402
from gen_hs_session_e import PAY, msg  # noqa: E402

UNAVAILABLE = 14


def trigger(p, cause):
    """(steps that lose the session, the SESSION_LOST step, the steps after it, SESSIONS_OPENED at the end, nonce queued) for
    a cause; the steps after the loss show that nothing of the lost messages is sent again, also in the next session."""
    q = L.renew(p, L.NEW[0])
    if cause == "close_received":
        return [p.rx(L.CLOSE)], L.lost("CLOSE_RECEIVED"), ["state HELLO", q.tx(q.hello_me(0, 0)), L.reopen(q), "tx -"], 2
    if cause == "peer_restart":
        r = L.renew(L.peer(p, L.B2), L.NEW[0])
        return ([p.rx(L.hp(p, L.B2, 0, p.nonce))], L.lost("PEER_RESTART"),
                ["state HELLO", r.tx(r.hello_me(0, L.B2)), L.reopen(r), "tx -"], 2)
    return ["down"], L.lost("TRANSPORT_DOWN"), ["state CLOSED", "tx -"], 1


def best_effort(v):
    """8.7: a fragmented best-effort publish with packets still to take (one of 3 taken) at the loss: no completion, nothing is
    sent afterwards. With an acknowledged publish in flight on channel 2 (its packet is taken first, so that the lower channel
    does not run ahead): its completion UNAVAILABLE comes, then SESSION_LOST; the best-effort message adds nothing."""
    p = L.pa("mt40", mtu=40)
    send, cut = msg("be", PAY)
    frags = cut(40)
    assert len(frags) == 3
    ack_pkt = P.data(2, P.PUBLISH, 0, P.h_publish(33) + b"\x01", True)
    for cause in ("close_received", "transport_down", "peer_restart"):
        trig, event, after, opened = trigger(p, cause)
        nonce = [] if cause == "transport_down" else L.nonce(L.NEW[0])
        for other in (False, True):
            ref = "8.7: %s, best effort, 3 packets (1 taken)" % cause.upper().replace("_", " ")
            ref += ", acked publish on ch 2: only that one completes" if other else ": no completion"
            v.case("session_lost_%s_best_effort_fragmented%s" % (cause, "_and_acked_other_channel" if other else ""), ref, p,
                   [nonce, v.run(p, "open"), [publish(2, 33, 1, b"\x01"), p.tx(ack_pkt)] if other else [], send, p.tx(frags[0]),
                    "now 1000", trig, [got_res(0, UNAVAILABLE)] if other else [], event, after,
                    count(SESSIONS_LOST=1, SESSIONS_OPENED=opened)], io=True)
