"""Handshake vectors, part g: the RELIABLE bit of HELLO from the transport facts (spec 3.4, 4.2), the HELLO repeat deadline while
a HELLO waits to be taken (6.5, 8.2) and a stray packet that arrives while a HELLO is pending (6.5, 8.2)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_hello_b import DATA1  # noqa: E402
from gen_hs_lib import P, count, publish  # noqa: E402

CRC = dict(integrity=0, mtu=24)   # a datagram binding with the CRC trailer (4.2: unit 24, usable packet size 20)


def caps(v):
    """3.4, 4.2: HELLO bit 0 RELIABLE is reliable AND ordered; ordered false adds the CRC trailer (integrity 0 or 1)."""
    for name, kw, bit, text in (
            ("reliable_unordered_crc", dict(CRC, ordered=0), 0, "reliable=1 ordered=0 integrity=0: bit 0 clear, CRC trailer"),
            ("reliable_unordered_integrity", dict(ordered=0, mtu=24), 0,
             "reliable=1 ordered=0 integrity=1: bit 0 clear, CRC trailer (ordered false)"),
            ("reliable_ordered_crc", dict(CRC), 1, "reliable=1 ordered=1 integrity=0: bit 1, CRC trailer"),
            ("reliable_ordered", {}, 1, "reliable=1 ordered=1 integrity=1: bit 1, no trailer")):
        p = L.pa("c_" + name, **kw)
        assert p.hello_me(0, 0)[15] == bit and p.crc == (name != "reliable_ordered")
        v.case("hs_caps_" + name, "3.4, 4.2: the HELLO of a link with " + text, p,
               [L.up(p.nonce), p.tx(p.hello_me(0, 0)), "tx -", "deadline 500", "state HELLO"])
    p = L.pa("c_reliable_unordered_crc", **dict(CRC, ordered=0, peer=dict(reliable=1)))
    pkt = P.data(1, P.PUBLISH, 0, L.PUB + b"\x01", True)
    v.case("hs_caps_reliable_unordered_progress_acks_in_use", "4.2, 6.5: own bit 0 clear (ordered=0), the peer's set: "
           "progress ACKs and ack_timeout 400, not 2000", p,
           [v.run(p, "open"), publish(1, 32, 1, b"\x01"), p.tx(pkt), "tx -", "now 399", "tx -", "now 400", p.tx(pkt), "tx -",
            count(RETRANSMITS=1), "state OPEN"])
    q = L.pa("c_reliable_ordered_crc", **CRC)
    v.case("hs_caps_reliable_ordered_ack_timeout_2000", "4.2, 6.5: both bits set (reliable=1 ordered=1, CRC trailer): "
           "ack_timeout 2000", q,
           [v.run(q, "open"), publish(1, 32, 1, b"\x01"), q.tx(pkt), "tx -", "now 1999", "tx -", "now 2000", q.tx(pkt), "tx -",
            count(RETRANSMITS=1), "state OPEN"])


def deadlines(v):
    """6.5, 8.2: no deadline from the repeat schedule while a schedule-driven HELLO is pending and not taken; the interval
    (500, 1000, 2000, 4000) counts from the take, also when the HELLO is taken late."""
    p = L.pa("a")
    q = L.renew(p, L.NEW[0])
    h0 = p.hello_me(0, 0)
    v.case("hs_deadline_none_before_first_take", "8.2, 6.5: after up, before tx: no deadline; after the tx at 70: 70 + 500", p,
           [L.up(p.nonce), "deadline -", "now 70", "deadline -", p.tx(h0), "deadline 570", "tx -", "state HELLO"])
    steps = [L.up(p.nonce), p.tx(h0), "deadline 500"]
    for due, take, nxt in ((500, 560, 1560), (1560, 1700, 3700), (3700, 3700, 7700)):
        steps += ["now %d" % due, "deadline -"] + (["now %d" % take, "deadline -"] if take != due else [])
        steps += [p.tx(h0), "tx -", "deadline %d" % nxt]
    v.case("hs_deadline_repeat_taken_late", "8.2, 6.5: a due repeat has no deadline until it is taken; then take time + 500 doubled "
           "(1000, 2000, 4000)", p, steps + ["state HELLO"])
    v.case("hs_deadline_none_in_new_hello_state", "8.2, 6.5: every entry into HELLO: no deadline until the first HELLO is taken", p,
           [L.nonce(L.NEW[0]), v.run(p, "open"), "now 1000", p.rx(L.CLOSE), L.lost("CLOSE_RECEIVED"), "state HELLO", "deadline -",
            "now 1030", q.tx(q.hello_me(0, 0)), "deadline 1530", "tx -"])


def stray(v):
    """6.5, 8.2: a stray packet that finds a HELLO pending asks for it too (when its limit allows): the HELLO taken is the last
    stray-caused HELLO, whether the first HELLO of the state or a due repeat asked for it as well."""
    p = L.pa("a")
    h0 = p.hello_me(0, 0)
    v.case("hs_stray_while_first_hello_pending", "6.5, 8.2: stray while the first HELLO is pending: one HELLO (at 10); limit counts from it", p,
           [L.up(p.nonce), p.rx(DATA1), count(NOT_ESTABLISHED=1), "deadline -", "now 10", p.tx(h0), "tx -", "deadline 510",
            "now 60", p.rx(DATA1), "tx -", "now 109", p.rx(DATA1), "tx -", "now 110", p.rx(DATA1), p.tx(h0), "tx -",
            "deadline 510", count(NOT_ESTABLISHED=4), "state HELLO"])
    v.case("hs_stray_while_repeat_hello_pending", "6.5, 8.2: stray while the due repeat is pending: one HELLO (at 520) for both; limit counts from it", p,
           [L.up(p.nonce), p.tx(h0), L.clock(500), p.rx(DATA1), count(NOT_ESTABLISHED=1), "deadline -", "now 520", p.tx(h0),
            "tx -", "deadline 1520", "now 570", p.rx(DATA1), "tx -", "now 619", p.rx(DATA1), "tx -", "now 620", p.rx(DATA1),
            p.tx(h0), "tx -", "deadline 1520", "now 1520", p.tx(h0), "deadline 3520", count(NOT_ESTABLISHED=4), "state HELLO"])
    v.case("hs_stray_blocked_by_limit_while_repeat_pending", "6.5, 8.2: stray HELLO at 450, the pending repeat is not stray-caused (limit): a stray at 550 gets one", p,
           [L.up(p.nonce), p.tx(h0), "now 450", p.rx(DATA1), p.tx(h0), "tx -", L.clock(500), p.rx(DATA1), "now 520", p.tx(h0), "tx -",
            "deadline 1520", "now 550", p.rx(DATA1), p.tx(h0), "tx -", "now 649", p.rx(DATA1), "tx -",
            "now 650", p.rx(DATA1), p.tx(h0), "tx -", "deadline 1520", count(NOT_ESTABLISHED=5), "state HELLO"])


def extra(v):
    """All cases of this part."""
    for f in (caps, deadlines, stray):
        f(v)
