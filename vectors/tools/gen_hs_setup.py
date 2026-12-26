"""Generator of vectors/setup.linkvec: SETUP, the agreement and OPEN (spec 8.5, 8.6, 9)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_dflt_hs  # noqa: E402
import gen_hs_lib as L  # noqa: E402
import gen_hs_setup_b  # noqa: E402
import gen_hs_setup_c  # noqa: E402
from gen_hs_lib import P, got_msg, got_res, publish  # noqa: E402

D3 = "00000000,09E263A3,38EFEE64,14BBBE7F"
PUB1 = P.data(1, P.PUBLISH, 0, L.PUB + b"\x01", True)
BE1 = P.data(1, P.PUBLISH, 0, L.PUB + b"\x01")


def ready(v):
    """Receive-ready comes with the peer's SETUP, before OPEN; OPEN needs both conditions."""
    p = L.pa("a")
    v.case("setup_before_receive_ready_not_open", "5.4 step 3, 8.3: before the peer's SETUP is processed: NOT_OPEN",
           p, [v.run(p, "estab"), p.rx(PUB1), p.tx(P.ack_final(1, 5, 0)), "tx -", p.rx(BE1), "tx -",
               "state ESTABLISHED"])
    v.case("setup_receive_ready_before_open", "5.4 step 3, 8.6: accepts messages once the peer's SETUP is processed; "
           "sends only in OPEN", p,
           [v.run(p, "estab"), L.setup_rx(p), p.tx(L.ACK), "state ESTABLISHED", p.rx(PUB1),
            got_msg(1, 32, 1, b"\x01"), p.tx(P.ack_final(1, 0, 0)), p.rx(BE1), got_msg(1, 32, 0, b"\x01"), "tx -",
            publish(1, 32, 0, b"\x01", "NOT_OPEN"), "tx -", p.rx(L.ACK), L.ev("OPEN", 3), "state OPEN"])
    v.case("setup_open_when_peer_setup_is_second", "8.6: OPEN when the peer's SETUP is processed after my SETUP "
           "was acknowledged", p,
           [v.run(p, "estab"), p.rx(L.ACK), "state ESTABLISHED", L.setup_rx(p), L.ev("OPEN", 3), "state OPEN",
            p.tx(L.ACK), "tx -"])
    v.case("setup_not_open_with_only_own_ack", "8.6: my SETUP acknowledged, the peer's not received: not OPEN", p,
           [v.run(p, "estab"), p.rx(L.ACK), "now 9999", "tx -", "state ESTABLISHED"])
    v.case("setup_not_open_with_only_peer_setup", "8.6: the peer's SETUP processed, mine not acknowledged: not OPEN", p,
           [v.run(p, "estab"), L.setup_rx(p), p.tx(L.ACK), "now 1999", "tx -", "state ESTABLISHED"])


def usable(i, p):
    """Steps: publish best effort with id i, which is usable, and the packet it sends."""
    return [publish(1, i, 0, b"\x01"), p.tx(P.data(1, P.PUBLISH, 0, P.h_publish(i) + b"\x01"))]


def rejected(i):
    """Steps: publish with id i is rejected locally (UNKNOWN_ID) and nothing is sent."""
    return [publish(1, i, 0, b"\x01", "UNKNOWN_ID"), "tx -"]


def ping(p):
    """Steps: my PING (seq 1 after the SETUP) is answered OK: control works."""
    return ["ping -> OK", p.tx(P.data(0, P.PING, 1, b"", True)), p.rx(P.ack_final(0, 0, 1)), got_res(0, 0)]


def agree(v, name, ref, p, events, count, extra=(), peer=None):
    """Case: my SETUP is acknowledged, then the peer's SETUP arrives: events in order, OPEN with count, then extra."""
    v.case(name, ref, p, [v.run(p, "estab"), p.rx(L.ACK), peer or L.setup_rx(p), [L.ev(*e) for e in events],
                          L.ev("OPEN", count), "state OPEN", p.tx(L.ACK), "tx -", extra])


def names(v):
    """Equal tables, a prefix either way, different tables, an empty table (spec 9.3)."""
    p = L.pa("a")
    agree(v, "setup_names_equal", "9.3: equal tables: m = 3, ids 32..34", p, [], 3, [usable(34, p), rejected(35)])
    outside = [rejected(i) for i in (0, 1, 31, 35, 12287, 12288, 16383, 16384, 65535)]
    outside += ["publish ch=1 id=0 ack=1 payload=01 -> UNKNOWN_ID", "publish ch=1 id=16384 ack=1 payload=01 -> UNKNOWN_ID"]
    outside += ["call ch=2 id=%d deadline=5000 payload=01 -> UNKNOWN_ID" % i for i in (0, 31, 35, 16384)]
    agree(v, "setup_ids_outside_range_unknown_id", "6.7, 9.3: every id outside 32..34 is UNKNOWN_ID locally, also 0 "
          "and above 16383", p, [], 3, [outside, "tx -", usable(32, p)])
    p = L.pa("n32", peer=dict(names=2, digests=D3[:26]))
    agree(v, "setup_names_peer_prefix", "9.3: the peer table is a prefix: k = 2 on both sides, m = 2", p, [], 2,
          [usable(33, p), rejected(34)])
    p = L.pa("n23", names=2, digests=D3[:26], peer=dict(names=3, digests=D3))
    agree(v, "setup_names_own_prefix", "9.3: my table is the prefix: m = 2", p, [], 2, [usable(33, p), rejected(34)])
    p = L.pa("nd", peer=dict(digests=D3[:-1] + "E"))
    agree(v, "setup_names_differ_same_size", "9.3: n = 3 both, digests differ: NAMES_DIFFER, m = 0, control works", p,
          [("NAMES_DIFFER",)], 0, [rejected(32), ping(p)])
    p = L.pa("np", peer=dict(names=2, digests="00000000,09E263A3,DEADBEEF"))
    agree(v, "setup_names_differ_in_prefix", "9.3: k = 2 on both sides with different digests: m = 0", p,
          [("NAMES_DIFFER",)], 0, [rejected(32)])
    p = L.pa("nh", digests="00000000,000000D3,000000D3,000000D3", peer=dict(names=5))
    odd = P.data(0, P.SETUP, 0, P.setup_payload(5, 0xD3, 0xBCA9AFE5, [1]), True)
    agree(v, "setup_names_peer_sends_own_n", "9.3 Hand-written: the peer sends k = 5, not m = 3: NAMES_DIFFER", p,
          [("NAMES_DIFFER",)], 0, [rejected(32)], [p.rx(odd)])
    p = L.pa("n30", peer=dict(names=0))
    agree(v, "setup_names_peer_empty", "9.3: m = 0 with an empty peer table: k = 0, digest 0, no NAMES_DIFFER", p, [],
          0, [rejected(32)])
    p = L.pa("n03", names=0, peer=dict(names=3, digests=D3))
    agree(v, "setup_names_own_empty", "9.3: m = 0, my table is empty: no NAMES_DIFFER", p, [], 0, [rejected(32)])
    p = L.pa("n00", names=0)
    agree(v, "setup_names_both_empty", "9.3, 9.4: both tables empty, both schemas 0: no event, OPEN with 0", p, [], 0,
          [rejected(32)])


def schema_codec(v):
    """Schema ids (9.4) and the codec choice (9.2): events, and what the sender does."""
    p = L.pa("sd", peer=dict(schema="11111111"))
    agree(v, "setup_schema_differs", "9.4: another schema digest: SCHEMAS_DIFFER, the session still opens", p,
          [("SCHEMAS_DIFFER",)], 3, usable(32, p))
    p = L.pa("sz", peer=dict(schema="00000000"))
    agree(v, "setup_schema_peer_has_none", "9.4: a side with no schemas sends 0, which differs from mine",
          p, [("SCHEMAS_DIFFER",)], 3)
    p = L.pa("c14", codecs="1,4", peer=dict(codecs="4,1"))
    agree(v, "setup_codec_common_found", "9.2: a common codec exists in both directions: no event; SETUP of two "
          "codecs is fragmented at 20", p, [], 3, usable(32, p))
    p = L.pa("c200", codecs="1,200", peer=dict(codecs="4,200"))
    agree(v, "setup_codec_common_is_reserved_id", "8.5, 9.2: a reserved id in both lists is a common codec", p, [], 3)
    p = L.pa("cn", codecs="1", peer=dict(codecs="4"))
    agree(v, "setup_codec_none_in_common", "9.2: no common codec: one event, no argument; payloads rejected, empty ones "
          "and received ones are not", p, [("NO_COMMON_CODEC",)], 3,
          [publish(1, 32, 0, b"\x01", "NO_CODEC"), "tx -", publish(1, 32, 0, b""),
           p.tx(P.data(1, P.PUBLISH, 0, L.PUB)), p.rx(PUB1), got_msg(1, 32, 1, b"\x01"),
           p.tx(P.ack_final(1, 0, 0))])
    ev = [("NAMES_DIFFER",), ("SCHEMAS_DIFFER",), ("NO_COMMON_CODEC",)]
    p = L.pa("ev", codecs="1", peer=dict(digests=D3[:-1] + "E", schema="11111111", codecs="4"))
    agree(v, "setup_event_order_with_open", "8.6: NAMES_DIFFER, SCHEMAS_DIFFER, NO_COMMON_CODEC, then OPEN "
          "in the same step", p, ev, 0)
    v.case("setup_event_order_open_later", "8.6: the same events at the peer's SETUP; OPEN only with my SETUP's ACK", p,
           [v.run(p, "estab"), L.setup_rx(p), [L.ev(*e) for e in ev], p.tx(L.ACK), "tx -", p.rx(L.ACK),
            L.ev("OPEN", 0), "state OPEN"])


def build():
    """Return the text of setup.linkvec."""
    v = L.Vec("setup.linkvec: SETUP, agreement and OPEN of spec 8.5, 8.6 and 9. Generated by gen_hs_setup.py.")
    v.head.append("Times are in ms from the start of the case; the default table has 3 entries (generator.md 5.3).")
    for f in (ready, names, schema_codec, gen_hs_setup_b.refused, gen_hs_setup_b.timing, gen_hs_setup_b.resend,
              gen_hs_setup_b.at_timeout, gen_hs_setup_c.no_digest, gen_hs_setup_c.not_a_refusal, gen_hs_setup_c.after_refusal, gen_hs_setup_c.after_busy, gen_dflt_hs.setup_timeout):
        f(v)
    return v.text() + "\n"


if __name__ == "__main__":
    sys.exit(L.main(build, "setup.linkvec", sys.argv[1:]))
