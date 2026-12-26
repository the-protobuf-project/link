"""Sx, Sc with several calls on one link, the grant built when taken and the BUSY schedule of spec 6.6 (for streaming)."""

import lk_pkt as P
from gen_strm_sc import CH, Msg, Sc

DELAYS = [100, 200, 400, 800, 1600, 3200, 3200, 3200]   # 6.6: the delay before each of the 8 resends, from the BUSY ACK


class Sx(Sc):
    """A call of a link that has more calls; they share the steps, the sequence numbers and the CAN_SEND flag."""

    def sibling(self, call, dl=None):
        """Another call of the same link and channel (same Vec, steps, seq and flag)."""
        t = Sx(self.v, self.p, call, dl or self.dl, self.size)
        t.steps, t.seq, t.g = self.steps, self.seq, self.g
        return t

    def raw(self, kind, body=b"", ch=CH, seq=None, ack=True):
        """A packet of the peer with any kind and body (a stray or malformed message); its seq is the next of the peer's
        direction on this channel unless given (a final status of any kind consumes it, 5.2)."""
        who = "e" if self.caller else "c"
        if seq is None and not ack:
            seq = 0                      # the best-effort space is not tracked; the cases use seq 0
        if seq is None:
            seq, self.seq[who] = self.seq[who], (self.seq[who] + 1) % 256
        return Msg([P.data(ch, kind, seq, body, ack)], seq, kind)

    def pseq(self):
        """The next seq of the peer's direction (it is used up: a message that gets any final status consumes it, 5.2)."""
        who = "e" if self.caller else "c"
        self.seq[who] = (self.seq[who] + 1) % 256
        return (self.seq[who] - 1) % 256

    def blocked(self, step, idle=True):
        """A send step whose result is WOULD_BLOCK (in the text of the step): the CAN_SEND flag is set (6.7).

        The step is followed by "tx -" (nothing to send) only with idle. When an END or a grant waits for a free
        position, the next call for bytes returns it (7.7), so the caller passes idle=False and writes that tx itself.
        """
        self.o(step, "tx -" if idle else [])
        self.flag = True

    def publish_acked(self, seq):
        """The final ACK OK of an acknowledged publish with this seq arrives: the publish completes (call=0), CAN_SEND after it if flagged."""
        self.rx(P.ack_final(CH, 0, seq))
        self.o("got result call=0 status=0 payload=-")
        if self.flag:
            self.can_send()

    def take_now(self):
        """The limit of a grant built now (7.7 rule 4): the current limit; granted becomes that value."""
        self.rcv.granted, self.rcv.pending = self.rcv.limit(), False
        return self.rcv.granted

    def busy_schedule(self, first, make, sends=9, t=0):
        """The first message was taken at t: the peer answers BUSY, after 100, 200, 400 ... ms (6.6) make() builds it again
        (a new seq) and it is taken; so on until the message has been sent 'sends' times. Returns (last Msg, its time)."""
        m = first
        for delay in DELAYS[:sends - 1]:
            self.acked(m, 1)
            self.o("now %d" % (t + delay - 1), "tx -", "now %d" % (t + delay))
            t += delay
            m = self.tx(make())
        return m, t
