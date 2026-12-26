"""Sc, the script of one streaming call (spec 7.7): messages, sequence numbers, credit counters and the CAN_SEND flag."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

import lk_pkt as P  # noqa: E402
import lk_strm as S  # noqa: E402
from lk_out import flat  # noqa: E402
from lk_wire import hx, u16  # noqa: E402

CH, IDENT = 3, 34    # the channel and the method of X8
CAN_SEND = "got event CAN_SEND"


class Msg:
    """One message of the call: its packets (cut for the packet size), its seq and its kind."""

    def __init__(self, pkts, seq, kind):
        """pkts is the list of packets of P.split."""
        self.pkts, self.seq, self.kind = pkts, seq, kind


class Sc:
    """The script of one call on channel 3 with the link p as the caller (role A) or the callee (B).

    Methods append steps to self.steps and track the sequence numbers of both directions, the credit counters of both
    streams (lk_strm Sender and Receiver) and the CAN_SEND flag of 6.7. Nothing is sent that the spec does not allow.
    """

    def __init__(self, v, p, call=1, dl=5000, size=20):
        """v: the Vec; p: the link under test; call: the call_id; dl: the deadline of the REQUEST in ms."""
        self.v, self.p, self.call, self.dl, self.size = v, p, call, dl, size
        self.caller = p.role == "A"
        self.seq, self.steps, self.g = {"c": 0, "e": 0}, [], {"flag": False}   # g is shared by the calls of one link
        self.snd, self.rcv = S.Sender(p.pr["stream_window"]), S.Receiver(p.cfg["stream_window"])
        self.k_out, self.k_in = (S.ITEM, S.RITEM) if self.caller else (S.RITEM, S.ITEM)
        self.k_gout, self.k_gin = (S.RGRANT, S.GRANT) if self.caller else (S.GRANT, S.RGRANT)
        self.side = "caller" if self.caller else "callee"

    @property
    def flag(self):
        """The CAN_SEND flag of 6.7: set by a send that returned WOULD_BLOCK, cleared by the event."""
        return self.g["flag"]

    @flag.setter
    def flag(self, value):
        """Set or clear the flag."""
        self.g["flag"] = value

    def o(self, *steps):
        """Append steps (nested lists allowed)."""
        self.steps += list(flat(steps))

    def m(self, kind, pl=b"", arg=0, seq=None):
        """Build a message of this call; its seq is the next of the sender's direction unless given."""
        who = "c" if kind in S.CALLER_KINDS else "e"
        if seq is None:
            seq, self.seq[who] = self.seq[who], (self.seq[who] + 1) % 256
        head = {P.REQUEST: lambda: P.h_request(IDENT, self.call, self.dl), P.REPLY: lambda: P.h_reply(self.call, arg),
                S.GRANT: lambda: S.h_grant(self.call, arg), S.RGRANT: lambda: S.h_grant(self.call, arg)}
        header = head.get(kind, lambda: u16(self.call))()
        return Msg(P.split(CH, kind, seq, header, pl, self.size, True), seq, kind)

    def back(self, who):
        """Give back the seq of a message dropped before a packet was taken (5.2): who is 'c' or 'e'."""
        self.seq[who] = (self.seq[who] - 1) % 256

    def ack(self, m, st=0):
        """The final ACK of message m with status st."""
        return P.ack_final(CH, st, m.seq)

    def tx(self, *xs):
        """Steps: the link returns these messages (a Msg: all its packets) or packets."""
        for x in xs:
            self.o([self.p.tx(k) for k in (x.pkts if isinstance(x, Msg) else [x])])
        return xs[0] if len(xs) == 1 else None

    def rx(self, *xs):
        """Steps: these messages or packets arrive from the peer."""
        for x in xs:
            self.o([self.p.rx(k) for k in (x.pkts if isinstance(x, Msg) else [x])])
        return xs[0] if len(xs) == 1 else None

    def acked(self, m, st=0):
        """The peer's final ACK for message m arrives; it frees a slot or the position (not with BUSY): CAN_SEND if flagged."""
        self.rx(self.ack(m, st))
        if self.flag and st != P.BUSY:
            self.can_send()

    def answer(self, m, st=0):
        """The link returns its final ACK with status st for the peer's message m."""
        self.tx(self.ack(m, st))

    def open(self, pl=b"", acked=True):
        """To OPEN, then the REQUEST (caller: call, taken, acknowledged; callee: received, delivered, answered)."""
        self.o(self.v.run(self.p, "open", not self.caller))
        return self.start(pl, acked)

    def start(self, pl=b"", acked=True):
        """The REQUEST of this call (the link is OPEN)."""
        r = self.m(P.REQUEST, pl)
        if self.caller:
            self.o("call ch=%d id=%d deadline=%d payload=%s -> OK call=%d" % (CH, IDENT, self.dl, hx(pl), self.call))
            self.tx(r)
            if acked:
                self.acked(r)
        else:
            self.rx(r)
            self.o("got request ch=%d id=%d call=%d deadline=%d payload=%s" % (CH, IDENT, self.call, self.dl, hx(pl)))
            self.answer(r)
        return r

    def put(self, pl, res="OK", take=True):
        """The application sends an item of its stream (ITEM or RITEM); with OK the link returns it (take)."""
        step = "%s call=%d payload=%s -> %s" % ("item" if self.caller else "ritem", self.call, hx(pl), res)
        self.o(step)
        if res != "OK":
            self.flag = self.flag or res == "WOULD_BLOCK"
            self.o("tx -")
            return None
        self.snd.send()
        return self.tx(self.m(self.k_out, pl)) if take else self.m(self.k_out, pl)

    def get(self, pl, st=0, deliver=True, ack=True):
        """An item of the peer's stream arrives; delivered (a callback) unless deliver is False; answered st."""
        m = self.rx(self.m(self.k_in, pl))
        if deliver:
            self.o("got %s call=%d payload=%s" % ("ritem" if self.caller else "item", self.call, hx(pl)))
        if st == 0:
            self.rcv.deliver()
        if ack:
            self.answer(m, st)
        return m

    def consume(self, n, res="OK"):
        """The application takes n items of the incoming stream."""
        self.o("consume side=%s call=%d n=%d -> %s" % (self.side, self.call, n, res))
        return self.rcv.consume(n) if res == "OK" else None

    def grant_out(self, ack=True):
        """The link takes its pending grant (the current limit, 7.7 rule 4) and, with ack, the peer acknowledges it."""
        m = self.tx(self.m(self.k_gout, arg=self.rcv.take()))
        if ack:
            self.acked(m)
        return m

    def grant_in(self, v, st=0):
        """A grant of the peer arrives (kind GRANT at the caller, RGRANT at the callee): CAN_SEND when it raises the limit
        and the flag is set (7.7 rule 5, 6.7); answered st."""
        m = self.rx(self.m(self.k_gin, arg=v))
        if st == 0 and self.snd.grant(v)[1] and self.flag:
            self.can_send()
        self.answer(m, st)
        return m

    def case(self, name, ref):
        """Add the steps so far as the case name of the Vec (the link is the pair under test)."""
        self.v.case(name, ref, self.p, self.steps)

    def can_send(self):
        """The event CAN_SEND; the flag of 6.7 must have been set by a WOULD_BLOCK before."""
        assert self.flag, "CAN_SEND without a flag"
        self.flag = False
        self.o(CAN_SEND)

    def reply_out(self, st=0, pl=b"", ack=True):
        """The callee's application replies (status st); the REPLY is taken and, with ack, acknowledged."""
        self.o("reply call=%d status=%d payload=%s -> OK" % (self.call, st, hx(pl)))
        m = self.tx(self.m(P.REPLY, pl, st))
        if ack:
            self.acked(m)
        return m

    def reply_in(self, st=0, pl=b"", seq=None):
        """The REPLY arrives at the caller: the call completes (status st, mapped by 7.5 when it is not a REPLY status)
        and the final ACK is returned; CAN_SEND follows the completion when the flag is set (6.7)."""
        m = self.rx(self.m(P.REPLY, pl, st, seq))
        self.o("got result call=%d status=%d payload=%s" % (self.call, st, hx(pl)))
        if self.flag:
            self.can_send()
        self.answer(m)
        return m
