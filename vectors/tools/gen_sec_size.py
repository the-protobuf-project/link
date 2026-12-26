"""Security vectors: sizes in a protected session (spec 4.2, 10.3): unit 41, the unit floor, set_mtu, a fragmented SECURE message."""

import lk_pkt as P
from gen_sec_lib import ack, flow, got_ref, go, la, lb, lost, noprot, renew, NAME
from lk_out import count, publish
from lk_seal import secure

PAYLOAD = bytes(range(40))  # X4: 40 bytes, 20-byte packets


def unit_41(v):
    """Unit 41: the SECURE message (53 bytes, plain) is fragmented; the sealed SETUP is 41 bytes; with and without progress ACKs."""
    for name, kw in (("reliable", {}), ("progress_acks", dict(reliable=0, frag_window=2, peer=dict(frag_window=2)))):
        for make in (la, lb):
            p = make("u41" + name[:1], mtu=41, **kw)
            v.case("unit_41_%s_%s_to_open" % (name, p.role.lower()), "4.2, 10.3, 6.2: unit 41, %s: two fragments of each SECURE message, "
                   "sealed SETUP of 41 bytes" % name.replace("_", " "), p, [go(v, p, "open"), "tx -", noprot(), "state OPEN"])
    q = la("u41q", mtu=244, peer=dict(max_packet=41))
    v.case("peer_max_packet_41_is_the_floor", "4.2: min(244, peer max_packet 41) = 41: the protected session starts", q,
           [go(v, q, "open"), "tx -", noprot(), "state OPEN"])


def app_messages(v):
    """A 40-byte publish at unit 41: inner packets of 20 bytes in sealed packets of 41, 41 and 34; X4 sealed."""
    pk = P.split(3, P.PUBLISH, 0, P.h_publish(32), PAYLOAD, 20, True)
    for name, kw in (("reliable", {}), ("progress_acks", dict(reliable=0, frag_window=2, peer=dict(frag_window=2)))):
        p = la("u41a" + name[:1], mtu=41, **kw)
        f = flow(p)
        mid = [f.tx(pk[0]), f.tx(pk[1]), "tx -", f.rx(P.ack_progress(3, 0, 14)), f.tx(pk[2])] if kw else [f.tx(x) for x in pk]
        end = [f.rx(ack(0, 0, 3)), "got result call=0 status=0 payload=-"]
        v.case("publish_40_bytes_sent_fragmented_%s" % name, "4.2, 6.1, X4: unit 41, 20-byte inner packets, each sealed (%s)" % name.replace("_", " "), p,
               [go(v, p, "open"), publish(3, 32, 1, PAYLOAD), mid, end, "tx -", noprot(), "state OPEN"])
        g = flow(p)
        got = "got message ch=3 id=32 ack=1 payload=" + PAYLOAD.hex().upper()
        rx = [g.rx(pk[0], 2), g.tx(P.ack_progress(3, 0, 14)), g.rx(pk[1], 3), g.rx(pk[2], 4)] if kw else [g.rx(x) for x in pk]
        v.case("publish_40_bytes_received_fragmented_%s" % name, "4.2, 6.2, X4: the peer's fragments are sealed; the ACKs too", p,
               [go(v, p, "open"), rx, got, g.tx(ack(0, 0, 3)), "tx -", noprot(), "state OPEN"])


def floor_case(v, p, name, ref, status=2, answer=False):
    """A case for a required link p that does not start (unit floor, own key): no SECURE message sent, one event with status.

    A responder is sent the SECURE message 1 of its peer, an initiator one only when answer is set (its message 2 is the stand-in);
    the link answers it with the status it reported and counts REFUSED_<status>, and no second event (10.3, 8.6).
    The session stays ESTABLISHED until setup_timeout, then it is lost and the side starts again at HELLO (8.6).
    """
    me, pr = p.nonce, p.pr["nonce"]
    if p.second:
        est = [p.rx(p.hello_pr(1, me)), got_ref(status), "state ESTABLISHED", p.tx(p.hello_me(1, pr))]
    else:
        est = [p.rx(p.hello_pr(0, me)), got_ref(status), "state ESTABLISHED", p.tx(p.hello_me(1, pr)), p.rx(p.hello_pr(1, me))]
    extra = [p.rx(secure(0, p.run().payload(2 if p.init else 1))), p.tx(ack(status, 0)), count(**{"REFUSED_" + NAME[status]: 1})] if answer or not p.init else []
    v.case(name, ref, p, [go(v, p, "hello"), est, extra, "tx -", lost(p), "tx -", noprot()])


def floor(v):
    """Below 41 a required side does not start (10.3 unit floor): SECURITY_REFUSED TOO_LARGE once, nothing else."""
    rows = ((lb, dict(mtu=40), "unit 40"), (la, dict(mtu=40), "unit 40"),
            (lb, dict(peer=dict(max_packet=40)), "peer max_packet 40"), (la, dict(peer=dict(max_packet=40)), "peer max_packet 40"))
    for i, (make, kw, text) in enumerate(rows):
        p = make("fl%d" % i, **kw)
        floor_case(v, p, "floor_%s_%s_%s" % (text.replace(" ", "_"), "initiator" if p.init else "responder", p.role.lower()),
                   "10.3: " + text + ": no SECURE message sent; one is answered TOO_LARGE; one event")


def own_key(v):
    """An initiator with no key for its own key_id does not start (10.3 own key): UNKNOWN_ID; below the floor too: TOO_LARGE."""
    p = lb("nk", key_id=2)
    floor_case(v, p, "initiator_without_key_for_its_key_id_does_not_start", "10.3, 8.6: no key for key_id 2: no SECURE message, no SETUP, UNKNOWN_ID once", 3)
    p = lb("nk2", key_id=2, mtu=40)
    floor_case(v, p, "initiator_without_key_and_below_the_floor_reports_the_floor", "10.3: no key for key_id 2 and unit 40: "
               "the unit floor is the one reported (TOO_LARGE)")
    p = lb("nk3", key_id=2)
    floor_case(v, p, "initiator_without_key_answers_a_secure_message_unknown_id", "10.3: no key for key_id 2: a SECURE message of the peer is answered UNKNOWN_ID, as reported", 3, answer=True)


def mtu_change(v):
    """set_mtu in a protected session: 41 is enough, 40 loses the session (cause MTU), a message in flight compares minus 21."""
    p = la("sm")
    nonce, hello = renew(p)
    v.case("set_mtu_41_keeps_the_session", "4.2: a unit of 41 is the smallest that holds a protected session", p,
           [go(v, p, "open"), "set_mtu 41", "tx -", "state OPEN", noprot()])
    v.case("set_mtu_40_loses_the_session", "4.2: a usable size below 41: the session is lost with the cause MTU, nothing in flight", p,
           [go(v, p, "open"), nonce, "set_mtu 40", "got event SESSION_LOST arg=MTU", "state HELLO", hello])
    big = bytes(range(250))
    pk = P.split(3, P.PUBLISH, 0, P.h_publish(32), big, 223, True)
    for mtu, text, lost in ((230, "230 - 21 = 209 is below the kept 223", True), (244, "the same size", False),
                            (300, "a larger unit", False)):
        f = flow(p)
        steps = [go(v, p, "open"), publish(3, 32, 1, big), f.tx(pk[0]), f.tx(pk[1])]
        if lost:
            steps += [nonce, "set_mtu %d" % mtu, "got result call=0 status=14 payload=-", "got event SESSION_LOST arg=MTU",
                      "state HELLO", hello]
        else:
            steps += ["set_mtu %d" % mtu, "tx -", "state OPEN"]
        v.case("set_mtu_%d_with_a_fragmented_publish_in_flight" % mtu, "4.2: both sizes minus 21: " + text, p, steps)


def busy_fragments(v):
    """BUSY for a fragmented SECURE message (the peer lost the slot): sent again as seq 1, same payload bytes (6.2, 6.6, 10.3)."""
    p = lb("ub", mtu=41)
    m = secure(0, p.run().payload(1))[3:]
    again = P.split(0, 3, 1, b"", m, 41, True)
    v.case("secure_fragmented_busy_resent_as_seq_1", "6.2, 6.6, 10.3: unit 41: BUSY for message 1: the same payload again as seq 1", p,
           [go(v, p, "estab"), p.rx(P.ack_final(0, 1, 0)), "now 100", [p.tx(x) for x in again], "tx -", p.rx(P.ack_final(0, 0, 1)),
            "state ESTABLISHED", noprot()])
