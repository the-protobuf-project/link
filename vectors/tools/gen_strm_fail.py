"""Failure of a stream message at its sender (spec 7.7, 7.5): caller side with the CANCEL that follows, callee side STREAM_FAILED."""

from gen_strm_lib import callee, caller, pay
from gen_strm_sc2 import Sx
from lk_strm import END

# the final ACK status of the refusal -> the status of section 7.5; 1 (BUSY) is only final after the 9th send;
# 8 is AUTH only for a SECURE message (3.3): for an item or a grant it is reserved, like 9 and 15, and gives INTERNAL (13)
STATUS = {2: 3, 3: 12, 4: 12, 5: 9, 6: 12, 7: 3, 8: 13, 9: 13, 15: 13}
NAME = {2: "too_large", 3: "unknown_id", 4: "unsupported", 5: "not_open", 6: "no_handler", 7: "malformed", 8: "status8", 9: "reserved9",
        15: "reserved15"}


def caller_fails(v):
    """ITEM, END or RGRANT refused: the call completes with the table status, the CANCEL goes, the entry is freed at its ACK."""
    for what in ("item", "end", "rgrant"):
        for st, code in STATUS.items():
            s = Sx(v, caller(1, 2))
            s.open()
            if what == "item":
                m = s.put(pay(1))
            elif what == "end":
                s.o("end call=1 -> OK")
                m = s.tx(s.m(END))
            else:
                s.get(pay(1))
                s.consume(1)
                m = s.grant_out(ack=False)
            s.acked(m, st)
            s.o("got result call=1 status=%d payload=-" % code)
            s.acked(s.tx(s.m(3)))
            s.o("tx -", "state OPEN")
            s.case("fail_%s_%s_caller" % (what, NAME[st]), "7.7, 7.5: %s refused with ACK status %d: the call completes %d, then the CANCEL"
                   % (what.upper(), st, code))


def callee_fails(v):
    """RITEM or GRANT refused: STREAM_FAILED with the table status; the entry stays; the application replies with that status."""
    for what in ("ritem", "grant"):
        for st, code in STATUS.items():
            s = Sx(v, callee(1, 2))
            s.open()
            if what == "ritem":
                m = s.put(pay(1))
            else:
                s.get(pay(1))
                s.consume(1)
                m = s.grant_out(ack=False)
            s.acked(m, st)
            s.o("got event STREAM_FAILED arg=1 status=%d" % code, "tx -")
            s.reply_out(code)
            s.o("tx -", "state OPEN")
            s.case("fail_%s_%s_callee" % (what, NAME[st]), "7.7, 7.5: %s refused with ACK status %d: STREAM_FAILED %d, then reply()"
                   % (what.upper(), st, code))
