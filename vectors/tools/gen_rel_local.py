"""Local rejections and WOULD_BLOCK of spec 6.7, for reliability.linkvec."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, count, got_res, pair, pl, pub  # noqa: E402
from lk_out import call, publish  # noqa: E402

PAY = bytes.fromhex("08D00F")
CALL = "call ch=2 id=33 deadline=5000 payload=08D00F -> "
PUB = "publish ch=%d id=%d ack=1 payload=%s -> "


def no_codec_link(v):
    """The link with no common codec (9.2) and the 'run' step that opens it; built once for the file."""
    if not hasattr(v, "no_codec"):
        nc, ok = pair("A", codecs="1", peer=dict(codecs="2")), P.ack_final(0, 0, 0)
        peer = [nc.rx(x) for x in nc.setup_packets("pr")]
        v.no_codec = (nc, L.macro(v, "open_no_codec_" + nc.key, [nc.hs("estab"), peer, "got event NO_COMMON_CODEC", nc.tx(ok),
                                                                 nc.rx(ok), "got event OPEN arg=3", "state OPEN"]))
    return v.no_codec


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
    nc, opened = no_codec_link(v)
    ok, peer = P.ack_final(0, 0, 0), [nc.rx(x) for x in nc.setup_packets("pr")]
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


def order(v):
    """6.7: several local rejections at once: the first of invalid argument, NOT_OPEN, UNKNOWN_ID, TOO_LARGE, NO_CODEC,
    WOULD_BLOCK is the result (pairs of rules that apply together); a rejected call is not a WOULD_BLOCK: no flag, no event."""
    a, (nc, opened), big, ref = pair("A"), no_codec_link(v), pl(257), "6.7: two rules at once: "

    def pb(ch, ident, payload, res, ack=1):
        """The step: publish and its local result."""
        return publish(ch, ident, ack, payload, res)

    def cl(ch, ident, deadline, payload, res):
        """The step: call and its local result."""
        return call(ch, ident, deadline, payload, res)

    v.case("local_order_invalid_argument_before_not_open", ref + "invalid argument comes before NOT_OPEN (state HELLO)", a,
           [v.run(a, "hello"), pb(4, 32, b"\x01", "INVALID_ARGUMENT"), cl(2, 33, 0, b"\x01", "INVALID_ARGUMENT"),
            cl(9, 33, 5000, b"\x01", "INVALID_ARGUMENT"), pb(1, 32, b"\x01", "NOT_OPEN"), "tx -", "state HELLO"])
    v.case("local_order_invalid_argument_first_in_open", ref + "invalid argument comes before UNKNOWN_ID and TOO_LARGE", a,
           [v.run(a, "open"), pb(4, 99, b"\x01", "INVALID_ARGUMENT"), pb(4, 32, big, "INVALID_ARGUMENT", 0),
            cl(2, 99, 2097152, b"\x01", "INVALID_ARGUMENT"), cl(2, 33, 0, big, "INVALID_ARGUMENT"), "tx -", "state OPEN"])
    v.case("local_order_not_open_before_unknown_id", ref + "NOT_OPEN comes before UNKNOWN_ID and TOO_LARGE (ESTABLISHED)", a,
           [v.run(a, "estab"), pb(1, 99, b"\x01", "NOT_OPEN"), pb(1, 32, big, "NOT_OPEN"), pb(1, 99, big, "NOT_OPEN", 0),
            cl(2, 0, 5000, big, "NOT_OPEN"), "tx -", "state ESTABLISHED"])
    v.case("local_order_unknown_id_before_too_large", ref + "UNKNOWN_ID comes before TOO_LARGE", a,
           [v.run(a, "open"), pb(1, 99, big, "UNKNOWN_ID"), pb(1, 0, big, "UNKNOWN_ID", 0), pb(1, 16384, big, "UNKNOWN_ID"),
            cl(2, 99, 5000, big, "UNKNOWN_ID"), pb(1, 32, big, "TOO_LARGE"), "tx -", "state OPEN"])
    v.case("local_order_too_large_before_no_codec", ref + "TOO_LARGE comes before NO_CODEC (no common codec)", nc,
           [opened, pb(1, 32, big, "TOO_LARGE"), cl(2, 33, 5000, big, "TOO_LARGE"), pb(1, 32, b"\x01", "NO_CODEC"), "tx -",
            "state OPEN"])
    v.case("local_order_unknown_id_before_no_codec", ref + "UNKNOWN_ID comes before NO_CODEC", nc,
           [opened, pb(1, 99, b"\x01", "UNKNOWN_ID"), pb(1, 32, b"\x01", "NO_CODEC"), "tx -", "state OPEN"])
    held = [pb(1, 32, b"", "OK"), nc.tx(pub(0, True, payload=b"")), "tx -"]
    v.case("local_order_no_codec_before_would_block", ref + "NO_CODEC before WOULD_BLOCK: no flag, so no CAN_SEND later", nc,
           [opened, held, pb(1, 32, b"\x01", "NO_CODEC"), nc.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "tx -", "state OPEN"])
    held = [pb(1, 32, b"\x02", "OK"), a.tx(pub(0, True, payload=b"\x02")), "tx -"]
    v.case("local_order_before_would_block_no_flag", ref + "all before WOULD_BLOCK: not counted, no CAN_SEND later", a,
           [v.run(a, "open"), held, pb(4, 32, b"\x01", "INVALID_ARGUMENT"), cl(1, 33, 0, b"\x01", "INVALID_ARGUMENT"),
            pb(1, 99, b"\x01", "UNKNOWN_ID"), pb(1, 32, big, "TOO_LARGE"), a.rx(P.ack_final(1, 0, 0)), got_res(0, 0),
            "tx -", "state OPEN"])
    t1 = pair("A", max_calls=1)
    v.case("local_order_before_full_call_table", ref + "a full table of issued calls (WOULD_BLOCK) comes last", t1,
           [v.run(t1, "open"), cl(2, 33, 5000, PAY, "OK call=1"), t1.tx(P.data(2, P.REQUEST, 0, P.h_request(33, 1, 5000) + PAY, True)),
            cl(3, 99, 5000, PAY, "UNKNOWN_ID"), cl(3, 33, 0, PAY, "INVALID_ARGUMENT"), cl(3, 33, 5000, big, "TOO_LARGE"),
            cl(3, 33, 5000, PAY, "WOULD_BLOCK"), "tx -", "state OPEN"])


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
