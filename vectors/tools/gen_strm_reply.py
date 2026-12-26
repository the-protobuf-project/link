"""A REPLY while a stream message of the call is in flight: the entry is Replied, CAN_SEND waits for its final ACK (spec 6.7, 7.4, 14.4)."""

import lk_pkt as P
from gen_strm_lib import caller, pay
from gen_strm_sc2 import Sx
from lk_strm import END

PUB = "publish ch=3 id=32 ack=1 payload=01 -> WOULD_BLOCK"
ITEM2 = "item call=1 payload=02 -> WOULD_BLOCK"


def reply_held(s):
    """The REPLY (status 0, no payload) arrives: the call completes and the final ACK goes, and no CAN_SEND is reported.

    The call entry is Replied (7.4): a message of the call is still in flight, so no entry, position or slot became free.
    Sc.reply_in would report CAN_SEND here when the flag is set; this step asserts that the flag stays set.
    """
    assert s.flag, "the case must set the flag first"
    m = s.rx(s.m(P.REPLY, b"", 0))
    s.o("got result call=1 status=0 payload=-")
    s.answer(m)
    s.o("tx -")


def in_flight(v):
    """6.7, 7.4, 14.4: the flag is set by a send that returned WOULD_BLOCK; the REPLY finds an ITEM, an END or an RGRANT in flight.

    The REPLY reports the completion only (the entry moves to Replied). The final ACK of the message frees the entry,
    the position and the slot: CAN_SEND is reported there, once, and no CANCEL is sent (Replied needs none).
    """
    for what in ("item", "end", "rgrant"):
        s = Sx(v, caller(1, 2))
        s.open()
        if what == "item":
            m = s.put(pay(1))
            s.blocked(ITEM2)
        elif what == "end":
            s.o("end call=1 -> OK")
            m = s.tx(s.m(END))
            s.blocked(PUB)
        else:
            s.get(pay(1))
            s.consume(1)
            m = s.grant_out(ack=False)
            s.blocked(PUB)
        reply_held(s)
        s.acked(m)
        assert not s.flag
        s.o("tx -", "state OPEN")
        s.case("reply_%s_in_flight_can_send_at_ack" % what,
               "6.7, 7.4, 14.4: the REPLY finds the %s in flight: completed, no CAN_SEND; CAN_SEND at the final ACK" % what.upper())
