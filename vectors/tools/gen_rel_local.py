"""Local rejections and WOULD_BLOCK of spec 6.7, for reliability.linkvec."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, count, got_res, pair, pl, pub  # noqa: E402

PAY = bytes.fromhex("08D00F")
CALL = "call ch=2 id=33 deadline=5000 payload=08D00F -> "
PUB = "publish ch=%d id=%d ack=1 payload=%s -> "


def not_open(v):
    """NOT_OPEN in CLOSED, HELLO and ESTABLISHED, except channel 0 in ESTABLISHED."""
    a = pair("A")
    v.case("local_not_open_closed", "6.7: no transport up (CLOSED): publish, call and ping are NOT_OPEN", a,
           [PUB % (1, 32, "01") + "NOT_OPEN", CALL + "NOT_OPEN", "ping -> NOT_OPEN", "tx -", "state CLOSED"])
    v.case("local_not_open_hello", "6.7: state HELLO: NOT_OPEN", a,
           [v.run(a, "hello"), PUB % (1, 32, "01") + "NOT_OPEN", CALL + "NOT_OPEN", "ping -> NOT_OPEN", "state HELLO"])
    v.case("local_not_open_established", "6.7: state ESTABLISHED: an application channel is NOT_OPEN", a,
           [v.run(a, "estab"), PUB % (1, 32, "01") + "NOT_OPEN", CALL + "NOT_OPEN", "state ESTABLISHED"])
    v.case("local_ping_in_established", "6.7: channel 0 messages are allowed in ESTABLISHED (own SETUP acknowledged)", a,
           [a.hs("estab"), a.rx(P.ack_final(0, 0, 0)), "state ESTABLISHED", "ping -> OK",
            a.tx(P.data(0, P.PING, 1, b"", True)), a.rx(P.ack_final(0, 0, 1)), got_res(0, 0), "tx -", "state ESTABLISHED"])


def arguments(v):
    """TOO_LARGE, UNKNOWN_ID, NO_CODEC and INVALID_ARGUMENT, each rejected locally with nothing sent."""
    a = pair("A")
    v.case("local_too_large_257", "6.7: payload above the peer max_message (256): TOO_LARGE, nothing sent", a,
           [v.run(a, "open"), PUB % (1, 32, pl(257).hex().upper()) + "TOO_LARGE", "tx -",
            CALL.replace("08D00F", pl(257).hex().upper()) + "TOO_LARGE", "tx -"])
    v.case("local_payload_256_accepted", "6.7: 256 bytes are not above the peer max_message", a,
           [v.run(a, "open"), "publish ch=1 id=32 ack=0 payload=%s -> OK" % pl(256).hex().upper()])
    for ident in (0, 31, 35, 12288, 16383, 16384):
        v.case("local_unknown_id_%d" % ident, "6.7, 9.3: id %d is outside 32..34 (0 and ids above 16383 too): UNKNOWN_ID, nothing sent" % ident, a,
               [v.run(a, "open"), PUB % (1, ident, "01") + "UNKNOWN_ID", "publish ch=1 id=%d ack=0 payload=01 -> UNKNOWN_ID" % ident,
                "call ch=2 id=%d deadline=5000 payload=01 -> UNKNOWN_ID" % ident, "tx -"])
    n0 = pair("A", names=0)
    v.case("local_unknown_id_empty_table", "6.7, 9.3: with no table (m = 0) every id is rejected", n0,
           [v.run(n0, "open"), PUB % (1, 32, "01") + "UNKNOWN_ID", "tx -"])
    nc, ok = pair("A", codecs="1", peer=dict(codecs="2")), P.ack_final(0, 0, 0)
    peer = [nc.rx(x) for x in nc.setup_packets("pr")]
    opened = L.macro(v, "open_no_codec_" + nc.key, [nc.hs("estab"), peer, "got event NO_COMMON_CODEC", nc.tx(ok), nc.rx(ok),
                                                    "got event OPEN arg=3", "state OPEN"])
    v.case("local_no_codec", "6.7, 9.2: no common codec: one event NO_COMMON_CODEC, then a non-empty payload is NO_CODEC", nc,
           [opened, PUB % (1, 32, "01") + "NO_CODEC", "publish ch=1 id=32 ack=0 payload=01 -> NO_CODEC",
            CALL + "NO_CODEC", "tx -"])
    v.case("local_no_codec_empty_payload", "9.2: a message with an empty payload is exempt from the codec rule", nc,
           [opened, PUB % (1, 32, "-") + "OK", nc.tx(pub(0, True, payload=b""))])
    v.case("local_no_codec_event_before_open", "8.6, 9.2: the peer SETUP is processed last: NO_COMMON_CODEC, then OPEN in that step",
           nc, [nc.hs("estab"), nc.rx(ok), "state ESTABLISHED", peer, "got event NO_COMMON_CODEC", "got event OPEN arg=3",
                nc.tx(ok), "state OPEN", "tx -"])
    for ch in (4, 15):
        v.case("local_invalid_channel_%d" % ch, "6.7: a channel this side does not have (4 channels): INVALID_ARGUMENT", a,
               [v.run(a, "open"), PUB % (ch, 32, "01") + "INVALID_ARGUMENT", "call ch=%d id=33 deadline=5000 payload=01 -> INVALID_ARGUMENT" % ch,
                "tx -"])
    for dl, res in ((0, "INVALID_ARGUMENT"), (2097152, "INVALID_ARGUMENT"), (1, "OK call=1"), (2097151, "OK call=1")):
        v.case("local_call_deadline_%d" % dl, "6.7: call deadline %d (valid range 1..2097151): %s" % (dl, res.split()[0]), a,
               [v.run(a, "open"), "call ch=2 id=33 deadline=%d payload=01 -> %s" % (dl, res)])


def blocking(v):
    """WOULD_BLOCK: in flight, no transmit slot, a full call table, a cancelled call; channel 0 never blocked by slots."""
    a = pair("A")
    v.case("local_would_block_no_slot", "5.5, 6.7: two transfers hold both slots: a third message is WOULD_BLOCK, also best effort", a,
           [v.run(a, "open"), PUB % (1, 32, pl(40).hex().upper()) + "OK", PUB % (2, 32, pl(40).hex().upper()) + "OK",
            PUB % (3, 32, "01") + "WOULD_BLOCK", "publish ch=3 id=32 ack=0 payload=01 -> WOULD_BLOCK", count(WOULD_BLOCK=2)])
    t2 = pair("A", max_calls=2)
    rq = lambda n: P.data(2, P.REQUEST, n, P.h_request(33, n + 1, 5000) + PAY, True)  # noqa: E731
    v.case("local_would_block_call_table_full", "6.7: a full table of issued calls (2) is WOULD_BLOCK", t2,
           [v.run(t2, "open"), CALL + "OK call=1", t2.tx(rq(0)), t2.rx(P.ack_final(2, 0, 0)), CALL + "OK call=2", t2.tx(rq(1)),
            t2.rx(P.ack_final(2, 0, 1)), CALL + "WOULD_BLOCK", count(WOULD_BLOCK=1), "tx -"])
    v.case("local_would_block_cancelled_call", "7.4, 6.7: after cancel() sends wait until the CANCEL has its final ACK, before "
           "and after it is taken", a,
           [v.run(a, "open"), CALL + "OK call=1", a.tx(P.data(2, P.REQUEST, 0, P.h_request(33, 1, 5000) + PAY, True)),
            a.rx(P.ack_final(2, 0, 0)), "cancel call=1 -> OK", got_res(1, 1), PUB % (2, 32, "01") + "WOULD_BLOCK",
            a.tx(P.data(2, P.CANCEL, 1, P.h_cancel(1), True)), PUB % (2, 32, "01") + "WOULD_BLOCK", a.rx(P.ack_final(2, 0, 1)),
            "got event CAN_SEND", PUB % (2, 32, "01") + "OK", a.tx(pub(2, True, ch=2))])
