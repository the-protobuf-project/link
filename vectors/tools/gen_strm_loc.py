"""The local rejection order of 6.7 for item, end and ritem: invalid argument, NOT_FOUND, NOT_OPEN, UNSUPPORTED, TOO_LARGE, NO_CODEC, WOULD_BLOCK."""

import lk_pkt as P
import lk_strm as S
from gen_rel_lib import macro
from gen_strm_lib import callee, caller
from gen_strm_sc2 import Sx
from lk_wire import hx

BIG = bytes(33)                   # above the 32 bytes of the peer's max_message
ACK0 = P.ack_final(0, 0, 0)
ROLES = (("caller", caller, "item"), ("callee", callee, "ritem"))


def link(mk, psw=2, nocodec=False):
    """The link under test (peer max_message 32; with nocodec: no common codec), its run step to ESTABLISHED/ready/OPEN."""
    peer = dict(max_message=32, **({"codecs": "2"} if nocodec else {}))
    return mk(2, psw, peer=peer, **({"codecs": "1"} if nocodec else {}))


def opened(v, p, nocodec):
    """The steps to OPEN; with no common codec the event NO_COMMON_CODEC comes after the peer's SETUP (9.2)."""
    if not nocodec:
        return v.run(p, "open", p.role == "B")
    steps = [p.hs("estab", p.role == "B"), [p.rx(x) for x in p.setup_packets("pr")], "got event NO_COMMON_CODEC", p.tx(ACK0),
             p.rx(ACK0), "got event OPEN arg=3", "state OPEN"]
    name = "open_nc_" + p.key
    return "run " + name if name in v.macros else macro(v, name, steps)


def start(v, mk, psw=2, nocodec=False):
    """A script on the link with the REQUEST of call 1 done (an empty payload: exempt from the codec rule)."""
    s = Sx(v, link(mk, psw, nocodec))
    s.o(opened(v, s.p, nocodec))
    s.start()
    return s


def sends(who, call, pl):
    """The send steps of a side for call: item or ritem with payload pl, and (caller) end; all as text."""
    kind = "item" if who == "caller" else "ritem"
    out = ["%s call=%d payload=%s -> " % (kind, call, hx(pl))]
    return out + (["end call=%d -> " % call] if who == "caller" else [])


def after_end(v):
    """6.7: an item or a second END after the END is an invalid argument, first of the order (no flag is set)."""
    s = start(v, caller, nocodec=True)
    s.o("end call=1 -> OK")
    m = s.tx(s.m(S.END))
    s.o("item call=1 payload=%s -> INVALID_ARGUMENT" % hx(BIG), "item call=1 payload=- -> INVALID_ARGUMENT",
        "end call=1 -> INVALID_ARGUMENT", "tx -")
    s.acked(m)
    s.o("tx -", "state OPEN")
    s.case("order_invalid_argument_first_caller", "6.7: after the END: ITEM and END are invalid arguments (not TOO_LARGE, NO_CODEC, "
           "WOULD_BLOCK); no flag")


def not_found(v):
    """6.7: NOT_FOUND comes before UNSUPPORTED, TOO_LARGE, NO_CODEC and WOULD_BLOCK; also with no call at all (ESTABLISHED)."""
    for who, mk, kind in ROLES:
        s = start(v, mk, 0, True)
        s.o(*[x + "NOT_FOUND" for x in sends(who, 9, BIG)], "tx -", "state OPEN")
        s.case("order_not_found_first_" + who, "6.7: call 9 is not open: NOT_FOUND, not UNSUPPORTED (W 0), TOO_LARGE, NO_CODEC")
    p = link(caller, 0)
    v.case("order_not_found_before_not_open", "6.7: ESTABLISHED, no call: NOT_FOUND, not NOT_OPEN", p,
           [v.run(p, "estab"), *[x + "NOT_FOUND" for x in sends("caller", 1, b"\x01")], "tx -", "state ESTABLISHED"])


def not_open(v):
    """6.7: a callee that is receive-ready, not OPEN, has the call: NOT_OPEN comes before UNSUPPORTED and TOO_LARGE."""
    for psw, name in ((0, "unsupported"), (2, "too_large")):
        p = link(callee, psw)
        s = Sx(v, p)
        s.o(v.run(p, "ready", True))
        s.start()
        s.o("ritem call=1 payload=%s -> NOT_OPEN" % hx(BIG), "tx -")
        s.rx(ACK0)
        s.o("got event OPEN arg=3", "state OPEN", "ritem call=1 payload=%s -> %s" % (hx(BIG), "UNSUPPORTED" if psw == 0 else "TOO_LARGE"),
            "tx -")
        s.case("order_not_open_before_" + name, "6.7: receive-ready, not OPEN: ritem is NOT_OPEN; after OPEN it is %s" % name.upper())


def middle(v):
    """6.7: UNSUPPORTED before TOO_LARGE; TOO_LARGE before NO_CODEC; NO_CODEC before WOULD_BLOCK (no flag, so no CAN_SEND)."""
    for who, mk, kind in ROLES:
        s = start(v, mk, 0, True)
        s.o(*[x + "UNSUPPORTED" for x in sends(who, 1, BIG)], "tx -", "state OPEN")
        s.case("order_unsupported_before_too_large_" + who, "6.7: peer W 0: %s is UNSUPPORTED, not TOO_LARGE or NO_CODEC" % kind)
        s = start(v, mk, 1, True)
        s.o("%s call=1 payload=%s -> TOO_LARGE" % (kind, hx(BIG)), "%s call=1 payload=01 -> NO_CODEC" % kind, "tx -", "state OPEN")
        s.case("order_too_large_before_no_codec_" + who, "6.7: %s of 33 bytes is TOO_LARGE; of 1 byte NO_CODEC" % kind)
        s = start(v, mk, 1, True)
        m = s.put(b"")
        s.o("%s call=1 payload=01 -> NO_CODEC" % kind, "%s call=1 payload=%s -> TOO_LARGE" % (kind, hx(BIG)), "tx -")
        s.acked(m)
        s.o("tx -", "state OPEN")
        s.case("order_no_codec_before_would_block_" + who, "6.7: credit used and the position held: NO_CODEC, TOO_LARGE; no flag")
        s = start(v, mk, 1)
        m = s.put(b"\x01")
        s.o("%s call=1 payload=01 -> WOULD_BLOCK" % kind, "tx -")
        s.flag = True
        s.acked(m)
        s.o("tx -", "state OPEN")
        s.case("order_would_block_last_" + who, "6.7: with nothing else wrong the send is WOULD_BLOCK (no credit; the position is held)")


def wrong_table(v):
    """7.4, 6.7: the call is open in the other table of this side only: NOT_FOUND (an item of the reply stream at the callee ...)."""
    s = start(v, callee)
    s.o("item call=1 payload=01 -> NOT_FOUND", "end call=1 -> NOT_FOUND", "tx -", "state OPEN")
    s.case("order_not_found_wrong_table_callee", "7.4, 6.7: ITEM and END name a call of the issued table: the callee has none: NOT_FOUND")
    s = start(v, caller)
    s.o("ritem call=1 payload=01 -> NOT_FOUND", "tx -", "state OPEN")
    s.case("order_not_found_wrong_table_caller", "7.4, 6.7: RITEM names a call of the served table: the caller has none: NOT_FOUND")
