"""bad_input cases for SETUP (spec 8.5, 8.6, 9) and for a received CLOSE (8.5)."""

import lk_pkt as P
from gen_bad_lib import A
from lk_out import count, publish
from lk_pair import Pair
from lk_wire import u16, u32, unhx

B = unhx
NAMES = P.tlv(1, u16(3) + u32(0x14BBBE7F))
SCHEMA = P.tlv(2, u32(0xBCA9AFE5))
CODECS = P.tlv(3, b"\x01")
STATUS = {"UNSUPPORTED": 4, "MALFORMED": 7, "TOO_LARGE": 2}


def refused(v):
    """A SETUP that is refused: answered, the event tells the status, the session stays ESTABLISHED."""
    rows = [("missing_codecs", NAMES + SCHEMA, "MALFORMED"), ("names_wrong_length", P.tlv(1, bytes(5)) + SCHEMA + CODECS, "MALFORMED"),
            ("names_twice", NAMES + NAMES + SCHEMA + CODECS, "MALFORMED"), ("out_of_order", SCHEMA + NAMES + CODECS, "MALFORMED"),
            ("tlv_runs_past_end", NAMES + SCHEMA + B("03 02 01"), "MALFORMED"), ("one_byte_left", NAMES + SCHEMA + CODECS + B("04"), "MALFORMED"),
            ("codecs_empty", NAMES + SCHEMA + P.tlv(3, b""), "MALFORMED"), ("codecs_nine", NAMES + SCHEMA + P.tlv(3, bytes(9)), "MALFORMED"),
            ("critical_last", NAMES + SCHEMA + CODECS + B("86 00"), "UNSUPPORTED"), ("critical_first", B("86 00") + NAMES + SCHEMA + CODECS, "UNSUPPORTED"),
            ("critical_after_malformed", P.tlv(1, bytes(5)) + B("86 00") + SCHEMA + CODECS, "MALFORMED"),
            ("too_large_65", bytes(65), "TOO_LARGE")]
    for name, payload, status in rows:
        pkt = P.data(0, P.SETUP, 0, payload, True)
        v.case("setup_refused_" + name, "8.5, 8.6: scanned left to right, the first failure decides", A,
               [v.run(A, "estab"), A.rx(pkt), "got event ESTABLISHED_NOT_OPEN arg=" + status,
                count(**{"REFUSED_" + status: 1}), A.tx(P.ack_final(0, STATUS[status], 0)), A.rx(P.ack_final(0, 0, 0)),
                "now 20000", "tx -", "state ESTABLISHED"])
    ok = P.data(0, P.SETUP, 0, NAMES + B("04 02 AA BB") + SCHEMA + B("05 00") + CODECS + B("06 01 01"), True)
    v.case("setup_skips_unknown_noncritical_tlvs", "8.5: types 0x04, 0x05, 0x06 are skipped anywhere", A,
           [v.run(A, "estab"), A.rx(ok), A.tx(P.ack_final(0, 0, 0)), A.rx(P.ack_final(0, 0, 0)),
            "got event OPEN arg=3", "state OPEN", "tx -"])


def differences(v):
    """NAMES_DIFFER, SCHEMAS_DIFFER, NO_COMMON_CODEC (one event, no argument) and a peer table that is a prefix."""
    def finish(pair, events, extra):
        """Steps after estab: the peer SETUP, its events, both ACKs, the OPEN event, then extra."""
        return [pair.rx(P.data(0, P.SETUP, 0, extra[0], True)), events, pair.tx(P.ack_final(0, 0, 0)),
                pair.rx(P.ack_final(0, 0, 0))]
    bad_names = P.tlv(1, u16(3) + u32(0x14BBBE7E)) + SCHEMA + CODECS
    v.case("names_differ_rejects_every_id", "9.3: diverged tables: NAMES_DIFFER, agreed count 0, ids rejected locally", A,
           [v.run(A, "estab"), finish(A, "got event NAMES_DIFFER", [bad_names]), "got event OPEN arg=0", "state OPEN",
            publish(1, 32, 0, b"\x01", "UNKNOWN_ID"), "tx -"])
    v.case("schemas_differ_continues", "9.4: other schema digest: SCHEMAS_DIFFER, the session opens", A,
           [v.run(A, "estab"), finish(A, "got event SCHEMAS_DIFFER", [NAMES + P.tlv(2, u32(1)) + CODECS]),
            "got event OPEN arg=3", "state OPEN"])
    v.case("no_common_codec_rejects_payloads", "9.2: no common codec: payloads rejected locally, empty ones are not", A,
           [v.run(A, "estab"), A.rx(P.data(0, P.SETUP, 0, NAMES + SCHEMA + P.tlv(3, b"\x04"), True)),
            "got event NO_COMMON_CODEC", A.tx(P.ack_final(0, 0, 0)), A.rx(P.ack_final(0, 0, 0)),
            "got event OPEN arg=3", publish(1, 32, 0, b"\x01", "NO_CODEC"), publish(1, 32, 0, b"", "OK"),
            A.tx(P.data(1, 0, 0, P.h_publish(32))), "tx -", count(WOULD_BLOCK=0)])
    p2 = Pair("p2", names=3, peer=dict(names=2, digests="00000000,09E263A3,38EFEE64"))
    v.case("names_prefix_agrees", "9.3: the peer table is a prefix: m = 2, id 34 is rejected", p2,
           [v.run(p2, "open"), publish(1, 34, 0, b"\x01", "UNKNOWN_ID"), publish(1, 33, 0, b"\x01"),
            p2.tx(P.data(1, 0, 0, P.h_publish(33) + b"\x01")), p2.rx(P.data(1, 0, 0, P.h_publish(34) + b"\x01", True)),
            count(REFUSED_UNKNOWN_ID=1), p2.tx(P.ack_final(1, 3, 0)), "tx -", "state OPEN"])


def close(v):
    """A received CLOSE loses the session (SESSION_LOST, CLOSE_RECEIVED) and restarts at HELLO with a new nonce."""
    for name, pkt in (("reason_0", P.data(0, P.CLOSE, 0, b"\x00")), ("reason_1", P.data(0, P.CLOSE, 0, b"\x01")),
                      ("no_reason", P.data(0, P.CLOSE, 0, b""))):
        new = P.hello(0x5566AA01, 0, 0, names=3)
        v.case("close_received_" + name, "8.5, 8.7: the CLOSE is honoured; HELLO again with a new nonce", A,
               [v.run(A, "open"), "nonce 5566AA01", A.rx(pkt), "got event SESSION_LOST arg=CLOSE_RECEIVED",
                "state HELLO", A.tx(new), "tx -", count(SESSIONS_LOST=1, SESSIONS_OPENED=1)])
