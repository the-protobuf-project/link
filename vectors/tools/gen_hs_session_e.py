"""Session vectors, part e: set_mtu and the cause MTU for a whole acknowledged message that waits for its final ACK and for a
best-effort message of several packets (spec 4.2, 8.7); the shared builder `loss` and the message shapes `msg` are used by part f."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, call, count, got_res, publish  # noqa: E402

PAY = bytes(range(100))   # needs fragments at every packet size used here (20 to 40)
UNAVAILABLE = 14


def msg(kind, payload):
    """(application step, cut(size, seq=0, dl=5000) -> packets) of a message of payload: kind "publish" is the acknowledged
    PUBLISH (channel 1, id 32), "be" the best-effort PUBLISH (channel 1), "request" the REQUEST of call 1 (channel 2, id 33,
    deadline 5000; dl is the deadline field the packets carry)."""
    if kind == "request":
        return call(2, 33, 5000, payload), lambda size, seq=0, dl=5000: P.split(
            2, P.REQUEST, seq, P.h_request(33, 1, dl), payload, size, True)
    return publish(1, 32, int(kind == "publish"), payload), lambda size, seq=0, dl=5000: P.split(
        1, P.PUBLISH, seq, L.PUB, payload, size, kind == "publish")


def loss(v, name, ref, p, new_mtu, kind, payload, taken=None):
    """Case: the message is made at the size of p (taken: how many of its packets are taken, all by default), set_mtu to
    new_mtu, then "now": the completion (UNAVAILABLE; a best-effort message has none), SESSION_LOST (MTU), state HELLO, a new
    nonce, and the next session sends the same message cut for new_mtu with seq 0."""
    send, cut = msg(kind, payload)
    q = L.renew(p, L.NEW[0])
    q.cfg = dict(p.cfg, mtu=new_mtu)
    assert q.size() < p.size()
    done = [] if kind == "be" else [got_res(1 if kind == "request" else 0, UNAVAILABLE)]
    again = [q.tx(q.hello_me(0, 0)), "tx -", "deadline 1500", L.reopen(q), send, [q.tx(x) for x in cut(q.size())], "tx -"]
    v.case(name, ref, p,
           [L.nonce(L.NEW[0]), v.run(p, "open"), send, [p.tx(x) for x in cut(p.size())[:taken]],
            "tx -" if taken is None else [], "set_mtu %d" % new_mtu, "now 1000", done, L.lost("MTU"), "state HELLO", again,
            count(SESSIONS_LOST=1, SESSIONS_OPENED=2)], io=True)


def whole(v):
    """4.2: the packet size kept for the message is compared, not the length of its packet: a whole acknowledged message made
    for size 40 waits for its final ACK; the new unit is below 40 and at least the length of the packet (or below 20)."""
    a = L.pa("mt40", mtu=40)
    ref = "4.2: whole message made for size 40, waits for its final ACK; "
    ten, n21 = bytes(range(10)), bytes(range(21))
    assert all(len(msg(k, x)[1](40)) == 1 and len(msg(k, x)[1](25)) == 1 for k, x in (("publish", n21), ("request", ten)))
    loss(v, "session_lost_mtu_whole_publish_unit_30", ref + "unit 30, packet 14 bytes", a, 30, "publish", ten)
    loss(v, "session_lost_mtu_whole_publish_unit_20", ref + "unit 20, packet 14 bytes", a, 20, "publish", ten)
    loss(v, "session_lost_mtu_whole_publish_unit_is_packet_length", ref + "unit 25 = packet length 25", a, 25, "publish", n21)
    loss(v, "session_lost_mtu_whole_request_unit_30", ref + "a REQUEST of 18 bytes, unit 30", a, 30, "request", ten)


def best_effort(v):
    """4.2: a best-effort message is in flight until its last packet is taken (loss), and not after it (no loss)."""
    a = L.pa("mt40", mtu=40)
    n = len(msg("be", PAY)[1](40))
    assert n > 2
    ref = "4.2: best effort of %d packets at size 40, " % n
    loss(v, "session_lost_mtu_best_effort_first_taken", ref + "one taken, unit 30", a, 30, "be", PAY, taken=1)
    loss(v, "session_lost_mtu_best_effort_last_not_taken", ref + "all but the last taken, unit 30", a, 30, "be", PAY, taken=n - 1)
    loss(v, "session_lost_mtu_best_effort_unit_20", ref + "two taken, unit 20", a, 20, "be", PAY, taken=2)
    send, cut = msg("be", PAY)
    v.case("mtu_smaller_best_effort_last_packet_taken", ref + "all taken: not in flight, unit 30, no loss", a,
           [v.run(a, "open"), send, [a.tx(x) for x in cut(40)], "tx -", "set_mtu 30", "now 1000", "tx -", "state OPEN", send,
            [a.tx(x) for x in cut(30, 1)], "tx -", count(SESSIONS_LOST=0), "state OPEN"], io=True)
