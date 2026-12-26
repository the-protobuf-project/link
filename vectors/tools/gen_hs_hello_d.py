"""Handshake vectors, part d: sizes frozen at ESTABLISHED and set_mtu (spec 8.1, 8.2 step 4, 4.2)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, got_res, publish  # noqa: E402


def sizes(v):
    """Peer sizes are those of its last HELLO before ESTABLISHED, then frozen; set_mtu moves only the local size."""
    k = L.pa("k", mtu=244)
    na, nb = k.nonce, k.pr["nonce"]
    pl = bytes(range(200))
    v.case("hs_sizes_frozen_max_packet", "8.1, 8.2 step 4: a later HELLO does not change the peer max_packet "
           "(200 bytes still fit one packet)", k,
           [v.run(k, "open"), "now 1000", k.rx(k.hello_pr(1, na, max_packet=30)), "tx -", publish(1, 32, 1, pl),
            k.tx(P.data(1, P.PUBLISH, 0, L.PUB + pl, True)), "tx -"])
    v.case("hs_sizes_frozen_max_message", "8.1, 8.2 step 4: a later HELLO does not change the peer max_message (256)", k,
           [v.run(k, "open"), "now 1000", k.rx(k.hello_pr(1, na, max_message=1024)), "tx -",
            publish(1, 32, 0, bytes(257), "TOO_LARGE"), "tx -", "state OPEN"])
    w = L.pa("w", reliable=0)
    pk = P.split(1, P.PUBLISH, 0, L.PUB, bytes(range(80)), 20, True)
    assert len(pk) > 4
    v.case("hs_sizes_frozen_frag_window", "8.1, 6.1: the peer frag_window (4) stays; progress ACKs are in use", w,
           [v.run(w, "open"), "now 1000", w.rx(w.hello_pr(1, na, frag_window=1)), "tx -",
            publish(1, 32, 1, bytes(range(80))), [w.tx(x) for x in pk[:4]], "tx -"])
    last = L.pa("l", mtu=244, peer=dict(max_packet=30))
    pk = P.split(1, P.PUBLISH, 0, L.PUB, bytes(range(40)), 30, True)
    v.case("hs_sizes_from_last_hello_in_hello", "8.2 step 3: in HELLO the sizes of the last valid HELLO are recorded", last,
           [L.up(na), last.tx(last.hello_me(0, 0)), last.rx(last.hello_pr(0, 0, max_packet=100)),
            last.tx(last.hello_me(0, nb)), last.rx(last.hello_pr(0, na)), "state ESTABLISHED",
            last.tx(last.hello_me(1, nb)), L.tail_open(last), publish(1, 32, 1, bytes(range(40))),
            [last.tx(x) for x in pk], "tx -"])


def mtu(v):
    """set_mtu: later messages use the new size, min(usable size, peer max_packet); a message in flight keeps its size."""
    pl = bytes(range(40))

    def two(name, ref, p, pl, size1, new_mtu, size2):
        """Case: one acknowledged publish at the old size, set_mtu, another one at the new size."""
        pk1 = P.split(1, P.PUBLISH, 0, L.PUB, pl, size1, True)
        pk2 = P.split(1, P.PUBLISH, 1, L.PUB, pl, size2, True)
        assert len(pk1) > 1
        v.case(name, ref, p,
               [v.run(p, "open"), publish(1, 32, 1, pl), [p.tx(x) for x in pk1], "tx -", p.rx(P.ack_final(1, 0, 0)),
                got_res(0, 0), "set_mtu %d" % new_mtu, publish(1, 32, 1, pl), [p.tx(x) for x in pk2], "tx -"])

    two("hs_set_mtu_next_message_larger", "4.2: a message started after set_mtu uses the larger size", L.pa("m"),
        pl, 20, 60, 60)
    two("hs_set_mtu_bounded_by_peer_max_packet", "4.2: the size is min(mtu, peer max_packet) = 40",
        L.pa("mp", peer=dict(max_packet=40)), bytes(range(60)), 20, 400, 40)
    two("hs_set_mtu_crc_binding_usable_size", "4.2: with the CRC trailer the usable size is the unit minus 4",
        L.pa("mc", integrity=0, mtu=24), bytes(range(30)), 20, 44, 40)
    p = L.pa("m")
    pk = P.split(1, P.PUBLISH, 0, L.PUB, pl, 20, True)
    v.case("hs_set_mtu_keeps_size_of_message_in_flight", "4.2: the size is kept for the message, retransmissions included",
           p, [v.run(p, "open"), publish(1, 32, 1, pl), [p.tx(x) for x in pk], "set_mtu 60", "now 1999", "tx -",
               "now 2000", [p.tx(x) for x in pk], "tx -"])
