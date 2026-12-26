"""Session vectors, part h: a timer due at the very time of the next entering step (spec 1; the step `clock MS`).

set_mtu while a retransmission is due or the last retry's timer is due, and a DATA packet, the final ACK or a HELLO that arrives
at exactly the time of the last retry's timer (spec 4.2, 6.4, 8.2, 8.3, 8.7): the timer runs first, then the step."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
import gen_hs_session_d as D  # noqa: E402
from gen_hs_lib import P, call, clock, count, got_res, publish  # noqa: E402

PAY, UNAVAILABLE, DL = D.PAY, 14, 60000   # DL: a call deadline that stays out of the way of the retries (up to 14000 ms)
TIMES = {"reliable": (2000, 6000, 14000), "progress_acks": (400, 1200, 2800, 6000, 9200, 12400)}   # 6.5: takes at 0, then these


def pkts(p, size, seq, kind):
    """The packets of the acknowledged PUBLISH (channel 1) or of the REQUEST (channel 2, call 1, deadline DL) of PAY."""
    if kind == "publish":
        return P.split(1, P.PUBLISH, seq, L.PUB, PAY, size, True)
    return P.split(2, P.REQUEST, seq, P.h_request(33, 1, DL), PAY, size, True)


def send(kind):
    """The application step that starts the message of kind publish or request."""
    return publish(1, 32, 1, PAY) if kind == "publish" else call(2, 33, DL, PAY)


def done(kind):
    """The completion of the message at a session loss: UNAVAILABLE."""
    return got_res(0 if kind == "publish" else 1, UNAVAILABLE)


def again(p, new_mtu, kind, t):
    """The link after a loss at t (a copy of p with the unit new_mtu) and the steps of its next session: HELLO, handshake, the
    message cut for the new packet size with seq 0, at t again."""
    q = L.renew(p, L.NEW[0])
    q.cfg = dict(p.cfg, mtu=new_mtu)
    return q, [q.tx(q.hello_me(0, 0)), "tx -", "deadline %d" % (t + 500), L.reopen(q), send(kind),
               [q.tx(x) for x in pkts(q, q.size(), 0, kind)], "tx -"]


def until_last(pk, times):
    """Steps: the packets pk (tx steps) are taken at 0 and again at every time of times but the last; then the clock is set to
    the last time: the timer of the last retry is due and nothing has entered the core since."""
    steps = [pk, "tx -"]
    for t in times[:-1]:
        steps += ["now %d" % t, pk, "tx -"]
    return steps + [clock(times[-1])]


def retx(v):
    """4.2, 6.4: set_mtu while a retransmission (not the last) is due: the timer runs first, the packets are made at the kept
    size; a smaller unit below the kept size then loses the session with the cause MTU (the message is still in flight)."""
    ref = "4.2, 6.4, 1: set_mtu, retransmission due at 2000: made at the kept size 40; "
    a, b = L.pa("mt40", mtu=40), L.pa("mtp", mtu=244, peer=dict(max_packet=40))
    for name, p, new, text, size in (("larger", a, 80, "unit 80, next message at 80", 80),
                                     ("smaller_enough", b, 100, "unit 100, size stays 40", 40)):
        pk = [p.tx(x) for x in pkts(p, 40, 0, "publish")]
        v.case("mtu_retransmission_due_" + name, ref + text, p,
               [v.run(p, "open"), send("publish"), pk, "tx -", clock(2000), "set_mtu %d" % new, "state OPEN", pk, "tx -",
                p.rx(P.ack_final(1, 0, 0)), got_res(0, 0), send("publish"), [p.tx(x) for x in pkts(p, size, 1, "publish")],
                "tx -", count(SESSIONS_LOST=0, RETRANSMITS=len(pk))], io=True)
    for kind in ("publish", "request"):
        q, nxt = again(a, 30, kind, 2000)
        v.case("session_lost_mtu_retransmission_due_" + kind, ref + "unit 30: MTU, no resend", a,
               [L.nonce(L.NEW[0]), v.run(a, "open"), send(kind), [a.tx(x) for x in pkts(a, 40, 0, kind)], "tx -",
                clock(2000), "set_mtu 30", done(kind), L.lost("MTU"), "state HELLO", nxt,
                count(SESSIONS_LOST=1, SESSIONS_OPENED=2, RETRANSMITS=0)], io=True)


def last_retry(v):
    """4.2, 6.4, 8.7: set_mtu while the timer of the last retry is due: RETRIES is reported by set_mtu (the completion first), the
    new unit size applies to the next session and causes no loss of the cause MTU."""
    a = L.pa("mt40", mtu=40)
    for kind, new, text in (("publish", 30, "unit 30"), ("request", 30, "unit 30, REQUEST"),
                            ("publish", 80, "unit 80")):
        pk = [a.tx(x) for x in pkts(a, 40, 0, kind)]
        q, nxt = again(a, new, kind, 14000)
        ref = "4.2, 6.4, 8.7: set_mtu, last retry due at 14000: RETRIES; the size is for the next session; "
        v.case("session_lost_retries_set_mtu_%s_%d" % (kind, new), ref + text, a,
               [L.nonce(L.NEW[0]), v.run(a, "open"), send(kind), until_last(pk, TIMES["reliable"]), "set_mtu %d" % new,
                done(kind), L.lost("RETRIES"), "state HELLO", nxt,
                count(SESSIONS_LOST=1, SESSIONS_OPENED=2, RETRANSMITS=2 * len(pk))], io=True)


def at_last_retry(v):
    """8.2, 8.3, 8.7: a DATA packet, the final ACK for the message in flight, a HELLO arrive at exactly the time of the last
    retry's timer: RETRIES (the completion UNAVAILABLE) first, then what state HELLO does with the packet."""
    for mode, times in TIMES.items():
        p = L.pa("a") if mode == "reliable" else L.pa("nr", reliable=0)
        q, end, nb = L.renew(p, L.NEW[0]), times[-1], p.pr["nonce"]
        pkt = P.data(1, P.PUBLISH, 0, L.PUB + b"\x01", True)
        for name, rx, text, hello, drops in (
                ("data", P.data(1, P.PUBLISH, 0, L.PUB + b"\x02", True), "a DATA packet", q.hello_me(0, 0), 1),
                ("final_ack", P.ack_final(1, 0, 0), "the final ACK", q.hello_me(0, 0), 1),
                ("hello", p.hello_pr(1, p.nonce), "a HELLO (E=1, old nonce)", q.hello_me(0, nb), 0)):
            ref = "6.4, 8.3, 1: last retry due at %d, %s arrives at %d: RETRIES, then state HELLO" % (end, text, end)
            v.case("session_lost_retries_then_%s_%s" % (name, mode), ref, p,
                   [L.nonce(L.NEW[0]), v.run(p, "open"), publish(1, 32, 1, b"\x01"), until_last([p.tx(pkt)], times), p.rx(rx),
                    done("publish"), L.lost("RETRIES"), "state HELLO", q.tx(hello), "tx -", "deadline %d" % (end + 500),
                    count(SESSIONS_LOST=1, NOT_ESTABLISHED=drops, UNSOLICITED_ACK=0, RETRANSMITS=len(times) - 1)], io=True)
