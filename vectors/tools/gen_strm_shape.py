"""The four method shapes of the convention table of spec 7.7, each side as the link under test."""

from gen_strm_lib import Sc, callee, caller, pay
from lk_strm import END

PL = bytes.fromhex("08D00F")
SHAPES = [("unary", 1, "single request, single reply: no item, no END", False, False),
          ("request_stream", 2, "request stream, single reply: ITEMs, END, REPLY with the response", True, False),
          ("reply_stream", 3, "single request, reply stream: RITEMs, no END, REPLY without payload", False, True),
          ("both_streams", 4, "request stream, reply stream: ITEMs, END, RITEMs, REPLY without payload", True, True)]


def request_stream(s, items):
    """The items of the request stream and the END: sent by the caller, received by the callee (7.7)."""
    if s.caller:
        for x in items:
            s.acked(s.put(x))
        s.o("end call=1 -> OK")
        s.acked(s.tx(s.m(END)))
        return
    for x in items:
        s.get(x)
    e = s.rx(s.m(END))
    s.o("got event REQUEST_END arg=1")
    s.answer(e)


def reply_stream(s, items):
    """The items of the reply stream: sent by the callee, received by the caller; no END (7.7)."""
    for x in items:
        s.get(x) if s.caller else s.acked(s.put(x))


def shapes(v):
    """Each shape of the convention table, with A and with B as the link under test."""
    for name, n, text, up, down in SHAPES:
        for who, mk in (("caller", caller), ("callee", callee)):
            s = Sc(v, mk(2, 2))
            s.open(b"" if up else PL)
            if up:
                request_stream(s, [pay(0xB1, 3), pay(0xB2, 3)])
            if down:
                reply_stream(s, [pay(0xC1, 4), pay(0xC2, 4)])
            if down:
                s.reply_in() if s.caller else s.reply_out()
            else:
                s.reply_in(0, PL) if s.caller else s.reply_out(0, PL)
            s.o("tx -", "state OPEN")
            s.case("shape_%d_%s_%s" % (n, name, who), "7.7: convention table, %s: %s" % (who, text))
