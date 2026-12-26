"""Generator of vectors/examples.linkvec: X1 to X7 of spec section 16 as link cases."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import lk_pkt as P
from lk_out import Vec, call, count, got_msg, got_res, publish
from lk_pair import Pair
from lk_wire import unhx

X1_PAYLOAD = unhx("08 CC 21 10 90 1C")
REQ_PAYLOAD = unhx("08 D0 0F")
BLE = dict(names=3)
RELIABLE0 = dict(reliable=0)
STREAM = dict(boundaries=0, integrity=0, ordered=1, reliable=0, names=3)


def x1(v):
    """X1: a best-effort reading; BLE both ways, serial as a receiver (the frames sent by the link are in X5)."""
    b = Pair("b", role="B", **BLE)
    steps = [v.run(b, "open", True)]
    for i in range(8):
        steps += [publish(1, 32, 0, X1_PAYLOAD), b.tx(P.data(1, 0, i, P.h_publish(32) + X1_PAYLOAD))]
    v.case("x1_ble_send_b", "X1 BLE: the 8th best-effort message of channel 1 has seq 7", b, steps)
    a = Pair("a", **BLE)
    v.case("x1_ble_receive_a", "X1 BLE: the first best-effort packet is accepted whatever its seq", a,
           [v.run(a, "open"), a.rx(P.data(1, 0, 7, P.h_publish(32) + X1_PAYLOAD)),
            got_msg(1, 32, 0, X1_PAYLOAD), "tx -", "state OPEN"])
    s = Pair("s", **STREAM)
    v.case("x1_serial_receive_a", "X1 serial: CRC trailer and COBS frame; A is ESTABLISHED and receive-ready", s,
           ["up 11223344", s.rx(s.hello_pr(0, s.nonce)), "state ESTABLISHED",
            s.rx(s.setup_packets("pr")[0]), s.rx(P.data(1, 0, 7, P.h_publish(32) + X1_PAYLOAD)),
            got_msg(1, 32, 0, X1_PAYLOAD), "state ESTABLISHED",
            "count CRC=0 COBS=0 EMPTY_FRAME=0 FRAME_TOO_LONG=0 OVERSIZE=0 PACKETS_IN=3"])


def x2(v):
    """X2: a call and its reply, A as the caller and B as the callee."""
    a = Pair("a", **BLE)
    req = P.split(2, P.REQUEST, 0, P.h_request(33, 1, 5000), REQ_PAYLOAD, 20, True)
    rep = P.split(2, P.REPLY, 0, P.h_reply(1, 0), REQ_PAYLOAD, 20, True)
    v.case("x2_a_caller", "X2 steps 1 to 4, A under test", a,
           [v.run(a, "open"), call(2, 33, 5000, REQ_PAYLOAD), a.tx(req[0]), a.rx(P.ack_final(2, 0, 0)),
            "tx -", a.rx(rep[0]), got_res(1, 0, REQ_PAYLOAD), a.tx(P.ack_final(2, 0, 0)), "tx -",
            "state OPEN"])
    b = Pair("b", role="B", **BLE)
    v.case("x2_b_callee", "X2 steps 1 to 4, B under test; the handler replies inside the call", b,
           [v.run(b, "open", True), "on_request reply status=0 payload=08D00F -> OK", b.rx(req[0]),
            "got request ch=2 id=33 call=1 deadline=5000 payload=08D00F", b.tx(P.ack_final(2, 0, 0)),
            b.tx(rep[0]), "tx -", b.rx(P.ack_final(2, 0, 0)), "tx -", "state OPEN"])


def x3(v):
    """X3: the handshake, each side as the link under test, step by step."""
    for key, role, second in (("a", "A", False), ("b", "B", True)):
        p = Pair(key, role=role, **BLE)
        steps = p.hs("open", second)
        v.case("x3_%s_handshake" % key, "X3 steps 1 to 8, %s under test (%s)" % (role, "second" if second else "first"),
               p, steps + [count(SESSIONS_OPENED=1, SESSIONS_LOST=0, RETRANSMITS=0)], io=True)


def x4(v):
    """X4: a 40-byte acknowledged publish in 20-byte packets, RELIABLE and the progress-ACK variant."""
    pl = bytes(range(40))
    pk = P.split(3, P.PUBLISH, 0, P.h_publish(35), pl, 20, True)
    a = Pair("a4", names=4)
    ack = P.ack_final(3, 0, 0)
    v.case("x4_a_sender", "X4: three fragments, final ACK; both RELIABLE", a,
           [v.run(a, "open"), publish(3, 35, 1, pl), [a.tx(p) for p in pk], "tx -", a.rx(ack),
            got_res(0, 0), "tx -"])
    b = Pair("b4", role="B", names=4)
    v.case("x4_b_receiver", "X4: three fragments, no progress ACK, final ACK", b,
           [v.run(b, "open", True), b.rx(pk[0]), "tx -", b.rx(pk[1]), "tx -", b.rx(pk[2]),
            got_msg(3, 35, 1, pl), b.tx(ack), "tx -"])
    vb = Pair("b4n", role="B", names=4, reliable=0, frag_window=2)
    v.case("x4_var_b_receiver", "X4 variant: not RELIABLE, frag_window 2: progress ACK after every fragment", vb,
           [v.run(vb, "open", True), vb.rx(pk[0]), vb.tx(P.ack_progress(3, 0, 14)), vb.rx(pk[1]),
            vb.tx(P.ack_progress(3, 0, 30)), vb.rx(pk[2]), got_msg(3, 35, 1, pl), vb.tx(ack), "tx -"])
    v.case("x4_var_b_gap", "X4 variant: packet 2 lost, packet 3 is a gap and repeats the progress ACK", vb,
           [v.run(vb, "open", True), vb.rx(pk[0]), vb.tx(P.ack_progress(3, 0, 14)), vb.rx(pk[2]),
            "count GAP=1", vb.tx(P.ack_progress(3, 0, 14)), "tx -", vb.rx(pk[1]),
            vb.tx(P.ack_progress(3, 0, 30)), vb.rx(pk[2]), got_msg(3, 35, 1, pl), vb.tx(ack), "tx -"])
    va = Pair("a4n", names=4, reliable=0, peer=dict(frag_window=2))
    v.case("x4_var_a_sender", "X4 variant: the peer window is 2, so two fragments go out, the third waits", va,
           [v.run(va, "open"), publish(3, 35, 1, pl), va.tx(pk[0]), va.tx(pk[1]), "tx -",
            va.rx(P.ack_progress(3, 0, 14)), va.tx(pk[2]), "tx -", va.rx(P.ack_progress(3, 0, 30)),
            va.rx(ack), got_res(0, 0), "tx -"])


def build():
    """Return the text of examples.linkvec (X5, X6 and X7 come from gen_examples2)."""
    import gen_examples2
    import gen_examples3
    v = Vec("examples.linkvec: X1 to X7 of spec section 16 as link cases. Generated by gen_all.py.", strict=True)
    v.head.append("Digests d(0)..d(3) are from generator.md 5.3; d(4) of the 4-entry tables is invented (opaque).")
    for f in (x1, x2, gen_examples3.x2_deadline, x3, x4, gen_examples2.x5, gen_examples2.x6, gen_examples2.x7):
        f(v)
    return v.text() + "\n"

if __name__ == "__main__":
    import gen_all
    sys.exit(gen_all.main(sys.argv[1:], only="examples.linkvec"))
