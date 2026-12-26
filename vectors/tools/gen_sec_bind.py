"""Security vectors: a datagram binding with the CRC trailer (4.3) and a stream binding (4.4) under a protected session."""

import lk_pkt as P
from gen_sec_lib import flow, go, got_pub, la, lb, noprot, pub, renew
from gen_sec_off import SEALED
from gen_sec_size import floor_case
from lk_out import count, publish
from lk_seal import flip
from lk_seal_pair import SPair
from lk_wire import hx


def crc_binding(v):
    """CRC trailer: the handshake and the sealed packets with the trailer around them; units of 45 and 44 (4.2)."""
    for make in (la, lb):
        p = make("c", integrity=0)
        v.case("crc_%s_to_open" % p.role.lower(), "4.3, 10.10: SECURE messages and SEALED packets carry the CRC trailer", p,
               [go(v, p, "open"), "tx -", noprot(), "state OPEN"])
    p = la("c45", integrity=0, mtu=45)
    v.case("crc_unit_45_a_to_open", "4.2: a unit of 45 with the trailer is a usable size of 41: the session starts", p,
           [go(v, p, "open"), "tx -", noprot(), "state OPEN"])
    floor_case(v, lb("c44", integrity=0, mtu=44), "crc_unit_44_floor_b", "4.2, 10.3: a unit of 44 is a usable size of 40: refused")
    q = la("c", integrity=0)
    f = flow(q)
    good = f.raw(pub(0, b"\x41"), 2)
    bad_crc = bytearray(q.wire(good, False))
    bad_crc[-1] ^= 1
    v.case("crc_sealed_bad_crc_is_a_crc_drop", "3.5 step 3: a wrong CRC on a SEALED packet: CRC, not AUTH; the counter stays free", q,
           [go(v, q, "open"), "rx " + hx(bad_crc), "tx -", noprot(), count(CRC=1), q.rx(good), got_pub(b"\x41"), "state OPEN"])
    tag_bad = flip(good, -1)
    v.case("crc_sealed_good_crc_bad_tag_is_auth", "4.3, 3.7: the CRC does not tell a genuine packet: a good CRC, a bad tag: AUTH", q,
           [go(v, q, "open"), q.rx(tag_bad), "tx -", noprot(AUTH=1), count(CRC=0)])
    v.case("crc_sealed_in_hello_is_stray_not_compared", "3.5 steps 3 and 6: state HELLO, wrong CRC: not compared; NOT_ESTABLISHED, stray HELLO", q,
           [go(v, q, "hello"), "rx " + hx(bad_crc), q.tx(q.hello_me(0, 0)), "tx -", noprot(), count(CRC=0, NOT_ESTABLISHED=1)])
    v.case("crc_unit_shorter_than_5_bytes", "3.5 step 3: a unit of 4 bytes: CRC in every state, before the type is a problem", q,
           [go(v, q, "open"), "rx 30010000", "tx -", noprot(), count(CRC=1), "state OPEN"])
    o = SPair("co", role="A", security="off", integrity=0)
    v.case("crc_off_sealed_with_a_bad_crc_is_bad_type", "3.5 step 2 before step 3: SEALED at an off side: BAD_TYPE, the CRC is not looked at", o,
           [go(v, o, "estab"), "rx " + hx(bad_crc), "tx -", noprot(), count(BAD_TYPE=1, CRC=0)])
    r = la("c", integrity=0)
    nonce, hello = renew(r)
    v.case("crc_set_mtu_45_keeps_the_session", "4.2: a unit of 45 is a usable size of 41", r, [go(v, r, "open"), "set_mtu 45", "state OPEN"])
    v.case("crc_set_mtu_44_loses_the_session", "4.2: a unit of 44 is a usable size of 40: cause MTU", r,
           [go(v, r, "open"), nonce, "set_mtu 44", "got event SESSION_LOST arg=MTU", "state HELLO", hello])


def stream_binding(v):
    """COBS frames: the handshake and sealed packets as frames, the extra 00 of 4.4, a packet cut in two chunks."""
    kw = dict(boundaries=0, integrity=0, reliable=0)
    for make in (la, lb):
        p = make("s", **kw)
        v.case("stream_%s_to_open" % p.role.lower(), "4.4, 10.10: every packet is a frame (COBS, CRC, 00); the first has the extra 00", p,
               [go(v, p, "open"), "tx -", noprot(), "state OPEN"])
    p = la("s41", mtu=41, **kw)
    v.case("stream_mtu_41_a_to_open", "4.2: a configured mtu of 41 counts packet bytes only: the session starts", p,
           [go(v, p, "open"), "tx -", noprot(), "state OPEN"])
    floor_case(v, lb("s40", mtu=40, **kw), "stream_mtu_40_floor_b", "4.2, 10.3: a configured mtu of 40: refused")
    q = la("s", **kw)
    good = q.wire(flow(q).raw(pub(0, b"\x41"), 2), False)
    v.case("stream_sealed_packet_in_two_chunks", "4.4: a frame may arrive in chunks; the packet is handed over at the 00", q,
           [go(v, q, "open"), "rx " + hx(good[:9]), "tx -", "rx " + hx(good[9:]), got_pub(b"\x41"), "tx -", noprot(), "state OPEN"])
    sealed = flow(q).raw(pub(0, b"\x41"), 2)
    wrong = bytearray(sealed + P.trailer(q.pr["nonce"], q.nonce, sealed))
    wrong[-1] ^= 1
    v.case("stream_sealed_frame_with_a_bad_crc", "4.3, 4.4: a frame whose CRC fails: CRC, not AUTH", q,
           [go(v, q, "open"), "rx " + hx(P.frame(bytes(wrong))), "tx -", noprot(), count(CRC=1), "state OPEN"])
    own = P.data(1, P.PUBLISH, 0, P.h_publish(32) + b"\x0A")
    g = flow(q)
    v.case("stream_extra_00_before_a_sealed_frame_after_100_ms", "4.4: the frame taken 100 ms after the previous one has the extra 00", q,
           [go(v, q, "open"), "now 100", publish(1, 32, 0, b"\x0A"), g.tx(own, lead=True), "now 199", publish(1, 32, 0, b"\x0B"),
            g.tx(P.data(1, P.PUBLISH, 1, P.h_publish(32) + b"\x0B")), "now 299", publish(1, 32, 0, b"\x0C"),
            g.tx(P.data(1, P.PUBLISH, 2, P.h_publish(32) + b"\x0C"), lead=True), "tx -"])
