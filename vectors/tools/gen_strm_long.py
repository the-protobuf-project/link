"""Counters past 255 (spec 7.7: all counters are u8 modulo 256): one stream of 300 items with W = 4, each side sending and receiving."""

from gen_strm_credit import ROLES
from gen_strm_lib import Sc
from lk_strm import Receiver

N, W = 300, 4


def item(i):
    """The payload of item i of the stream: two bytes, i mod 256 and i div 256, so that no two items are alike."""
    return bytes([i % 256, i // 256])


def received(v):
    """The link receives 300 items; it takes 2 at a time and grants: sent, received, consumed, granted and the limit all pass 255."""
    for who, mk in ROLES:
        s = Sc(v, mk(W, W))
        s.open()
        for i in range(N):
            s.get(item(i))
            if i % 2:
                s.consume(2)
                s.grant_out()
        assert s.rcv.received == N % 256 and s.rcv.consumed == N % 256
        s.reply_in() if s.caller else s.reply_out()
        s.o("tx -", "state OPEN")
        s.case("long_receive_%s" % who, "7.7: %s receives 300 items with W=4, a grant for every 2 taken; the u8 counters wrap" % who)


def sent(v):
    """The link sends 300 items; the peer takes 4 at a time and grants: the limit of every grant is (consumed + 4) mod 256."""
    for who, mk in ROLES:
        s = Sc(v, mk(W, W))
        s.open()
        peer = Receiver(W)
        for i in range(N):
            if not s.snd.credit():
                s.put(item(i), "WOULD_BLOCK")
                peer.consume(W)
                s.grant_in(peer.take())
            s.acked(s.put(item(i)))
            peer.deliver()
        assert s.snd.sent == N % 256
        s.o("end call=1 -> OK") if s.caller else None
        if s.caller:
            s.acked(s.tx(s.m(5)))
        else:
            s.reply_out()
        s.o("tx -", "state OPEN")
        s.case("long_send_%s" % who, "7.7: %s sends 300 items with W=4; the sent counter and every limit wrap past 255" % who)
