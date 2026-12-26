"""Session vectors, part d: set_mtu and the cause MTU (spec 4.2, 8.7): a unit smaller than the packet size of a message in
flight loses the session inside set_mtu itself (the step takes the time of the case); the cases without a loss; a larger unit."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, call, count, got_res, publish  # noqa: E402

PAY = bytes(range(100))   # needs fragments at every packet size used here (20 to 100)
UNAVAILABLE = 14


def pkts(p, size, seq=0, kind="publish"):
    """The packets of the acknowledged PUBLISH (channel 1) or REQUEST (channel 2, id 33, call 1) of PAY at this packet size."""
    if kind == "publish":
        return P.split(1, P.PUBLISH, seq, L.PUB, PAY, size, True)
    return P.split(2, P.REQUEST, seq, P.h_request(33, 1, 5000), PAY, size, True)


def send(kind):
    """The application step that starts the message of kind publish or request."""
    return publish(1, 32, 1, PAY) if kind == "publish" else call(2, 33, 5000, PAY)


def next_session(p, new_mtu, kind):
    """The link after the loss: new nonce, new unit size (a copy of p), and the steps of its next session: the handshake, then
    the same message cut for the new packet size, with seq 0 again."""
    q = L.renew(p, L.NEW[0])
    q.cfg = dict(p.cfg, mtu=new_mtu)
    return q, [q.tx(q.hello_me(0, 0)), "tx -", "deadline 1500", L.reopen(q), send(kind),
               [q.tx(x) for x in pkts(q, q.size(), 0, kind)], "tx -"]


def lost(v, name, ref, p, new_mtu, kind="publish", taken=None):
    """Case: the message is in flight (taken: how many of its packets were taken, all by default), at 1000 set_mtu to a size
    below its packet size: the completion (UNAVAILABLE), SESSION_LOST (MTU), state HELLO, a new nonce, the next session."""
    size = p.size()
    pk = pkts(p, size, 0, kind)
    assert len(pk) > 2 and all(len(x) <= size for x in pk)
    done = got_res(0 if kind == "publish" else 1, UNAVAILABLE)
    q, again = next_session(p, new_mtu, kind)
    assert q.size() < size
    v.case(name, ref, p,
           [L.nonce(L.NEW[0]), v.run(p, "open"), send(kind), [p.tx(x) for x in pk[:taken]], "tx -" if taken is None else [],
            "now 1000", "set_mtu %d" % new_mtu, done, L.lost("MTU"), "state HELLO", again,
            count(SESSIONS_LOST=1, SESSIONS_OPENED=2)], io=True)


def losses(v):
    """8.7, 4.2: every shape of a message in flight, and the boundary one byte below the packet size (unit or peer max_packet)."""
    ref = "4.2, 8.7: set_mtu below the size in flight, MTU reported by set_mtu: "
    a = L.pa("mt40", mtu=40)
    lost(v, "session_lost_mtu_publish_all_taken", ref + "unit 40 to 30, all packets taken", a, 30)
    lost(v, "session_lost_mtu_publish_partly_taken", ref + "unit 40 to 30, one packet taken", a, 30, taken=1)
    lost(v, "session_lost_mtu_request", ref + "a REQUEST in flight, unit 40 to 30", a, 30, kind="request")
    lost(v, "session_lost_mtu_unit_to_20", ref + "unit 40 to 20", a, 20)
    b = L.pa("mtp", mtu=244, peer=dict(max_packet=40))
    lost(v, "session_lost_mtu_one_below_peer_limited_size", ref + "size 40 (peer max_packet), unit 39", b, 39)
    c = L.pa("mtc", integrity=0, mtu=244, peer=dict(max_packet=40))
    lost(v, "session_lost_mtu_crc_unit_43", ref + "CRC trailer: unit 43 is usable 39 < 40", c, 43)


def no_loss(v):
    """4.2: a smaller unit that still holds the packet size of the message in flight (the peer's max_packet limits it), or with
    nothing in flight: no loss; the message is retransmitted at its packet size."""
    ref = "4.2: set_mtu smaller, no loss: "
    for name, p, new, text in (("100_peer_limited", L.pa("mtp", mtu=244, peer=dict(max_packet=40)), 100, "unit 100, size 40 (peer max_packet)"),
                               ("40_equal_to_size", L.pa("mtp", mtu=244, peer=dict(max_packet=40)), 40, "unit 40 = size 40"),
                               ("crc_unit_44", L.pa("mtc", integrity=0, mtu=244, peer=dict(max_packet=40)), 44,
                                "CRC trailer: unit 44 is usable 40")):
        pk, nxt = pkts(p, 40), pkts(p, 40, 1)
        v.case("mtu_smaller_enough_" + name, ref + text, p,
               [v.run(p, "open"), send("publish"), [p.tx(x) for x in pk], "tx -", "now 1000", "set_mtu %d" % new, "tx -",
                "state OPEN", "now 2000", [p.tx(x) for x in pk], "tx -", p.rx(P.ack_final(1, 0, 0)), got_res(0, 0),
                send("publish"), [p.tx(x) for x in nxt], "tx -", count(SESSIONS_LOST=0, RETRANSMITS=len(pk)), "state OPEN"], io=True)
    p = L.pa("mt40", mtu=40)
    v.case("mtu_smaller_nothing_in_flight", ref + "nothing in flight; next message cut for 20", p,
           [v.run(p, "open"), "now 1000", "set_mtu 20", "tx -", "state OPEN", send("publish"),
            [p.tx(x) for x in pkts(p, 20)], "tx -", count(SESSIONS_LOST=0), "state OPEN"], io=True)
    v.case("mtu_smaller_after_message_completed", ref + "message done; next one cut for 20", p,
           [v.run(p, "open"), send("publish"), [p.tx(x) for x in pkts(p, 40)], p.rx(P.ack_final(1, 0, 0)), got_res(0, 0),
            "now 1000", "set_mtu 20", "tx -", "state OPEN", send("publish"), [p.tx(x) for x in pkts(p, 20, 1)], "tx -",
            count(SESSIONS_LOST=0), "state OPEN"], io=True)


def larger(v):
    """4.2: set_mtu to a larger size while a message is in flight: it keeps its packet size, retransmissions included; the next
    message is cut for the larger size."""
    p = L.pa("mt40", mtu=40)
    pk = pkts(p, 40)
    v.case("mtu_larger_message_in_flight_keeps_size", "4.2: unit 80 with a message in flight: it keeps 40; the next uses 80", p,
           [v.run(p, "open"), send("publish"), [p.tx(x) for x in pk], "tx -", "now 1000", "set_mtu 80", "tx -", "now 2000",
            [p.tx(x) for x in pk], "tx -", p.rx(P.ack_final(1, 0, 0)), got_res(0, 0), send("publish"),
            [p.tx(x) for x in pkts(p, 80, 1)], "tx -", count(SESSIONS_LOST=0, RETRANSMITS=len(pk)), "state OPEN"], io=True)
