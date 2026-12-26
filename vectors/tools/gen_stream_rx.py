"""Stream receiver (spec 4.4): chunks, garbage and resync, a lost delimiter, Fmax, empty and non-canonical frames."""

import lk_pkt as P
from gen_stream_lib import READING, link, macro, pub, rxb
from lk_out import count, got_msg
from lk_wire import cobs_decode, cobs_encode, crc_with_prefix, hx, u32, unhx

GOT = [got_msg(1, 32, 0, READING)]


def fr(p, pkt):
    """The frame (with delimiter) that the peer sends for pkt."""
    return p.wire(pkt, False)


def chunks(v):
    """Frames split over chunks, and several frames in one chunk (the frame ends at its 00)."""
    a = link("s")
    f1, f2 = fr(a, pub(1)), fr(a, pub(2))
    base = [macro(v, a)]
    v.case("stream_rx_frame_in_three_chunks", "4.4: the frame is complete at its 00, not before", a,
           base + [rxb(f1[:5]), rxb(f1[5:-1]), rxb(f1[-1:]), got_msg(1, 32, 0, READING), "tx -", "state OPEN"])
    v.case("stream_rx_byte_by_byte", "4.4: one byte per chunk", a,
           base + [rxb(f1[i:i + 1]) for i in range(len(f1))] + GOT + ["tx -", count(CRC=0, COBS=0), "state OPEN"])
    v.case("stream_rx_two_frames_in_one_chunk", "4.4: two frames in one chunk are two packets", a,
           base + [rxb(f1 + f2), GOT[0], got_msg(1, 32, 0, READING), "tx -", count(EMPTY_FRAME=0, CRC=0), "state OPEN"])
    v.case("stream_rx_frame_end_and_start_in_one_chunk", "4.4: a chunk ends one frame and starts the next", a,
           base + [rxb(f1 + f2[:6]), GOT[0], rxb(f2[6:]), GOT[0], "tx -", "state OPEN"])
    v.case("stream_rx_leading_00_is_empty_frame", "4.4: the extra 00 of a sender is an EMPTY_FRAME, counted and ignored", a,
           base + [rxb(b"\x00" + f1), GOT[0], count(EMPTY_FRAME=1), "tx -", "state OPEN"])
    v.case("stream_rx_empty_frames", "3.5 step 1, 4.4: 00 bytes alone are empty frames; nothing is sent", a,
           base + [rxb(b"\x00"), rxb(b"\x00\x00"), count(EMPTY_FRAME=3), "tx -", rxb(f1), GOT[0], "state OPEN"])
    h = link("s")
    v.case("stream_rx_empty_frame_in_hello", "4.4: an empty frame in HELLO: EMPTY_FRAME, no stray HELLO", h,
           ["up 11223344", "tx 00" + hx(h.wire(h.hello_me(0, 0), True)), rxb(b"\x00"), count(EMPTY_FRAME=1), "tx -",
            "state HELLO"])


def frame_units(v):
    """3.5 step 1, 3.6 PACKETS_IN: the frame 01 is an empty unit (EMPTY_FRAME); only frames handed to 3.5 are counted in
    PACKETS_IN (a CRC failure or OVERSIZE is counted; an empty frame, a COBS error and FRAME_TOO_LONG are not)."""
    a, h = link("s"), link("s")
    f1, f2 = fr(a, pub(1)), fr(a, pub(2))
    base = [macro(v, a)]
    v.case("stream_rx_frame_01_is_empty_frame", "3.5 step 1, 4.4: the frame 01 decodes to zero bytes: EMPTY_FRAME, not COBS", a,
           base + [rxb(b"\x01\x00"), count(EMPTY_FRAME=1, COBS=0, CRC=0), "tx -", rxb(f1), GOT[0], "state OPEN"])
    v.case("stream_rx_frame_01_in_hello", "4.4: the frame 01 in HELLO: EMPTY_FRAME, no stray HELLO", h,
           ["up 11223344", "tx 00" + hx(h.wire(h.hello_me(0, 0), True)), rxb(b"\x01\x00"), count(EMPTY_FRAME=1, COBS=0),
            "tx -", "state HELLO"])
    bad = P.frame(pub(3) + bytes([1, 2, 3, 4]))
    v.case("stream_rx_packets_in_counts_handed_units", "3.6: PACKETS_IN counts f1, f2 and a CRC failure, not 00, 01, a COBS error, a long frame",
           a, base + [rxb(f1), GOT[0], rxb(b"\x00"), rxb(unhx("11 22 33 00")), rxb(b"\x01\x00"), rxb(b"\x01" * 250 + b"\x00"), rxb(bad),
                      rxb(f2), GOT[0], count(EMPTY_FRAME=2, COBS=1, FRAME_TOO_LONG=1, CRC=1), "tx -", "state OPEN"],
           PACKETS_IN=7)


def short_units(v):
    """A frame that decodes to fewer than 5 bytes is a CRC drop in every state, before the state is looked at (3.5 step 3)."""
    a = link("s")
    short = rxb(P.frame(pub(1)[:4]))
    v.case("stream_rx_decoded_unit_of_4_bytes_in_closed", "3.5 step 3, 4.4: a frame decoding to 4 bytes: CRC, not NOT_ESTABLISHED", a,
           [short, count(CRC=1, NOT_ESTABLISHED=0, COBS=0), "tx -", "state CLOSED"])
    v.case("stream_rx_decoded_unit_of_4_bytes_in_hello", "3.5 step 3, 4.4: the same in HELLO: CRC and no stray HELLO", a,
           ["up 11223344", "tx 00" + hx(a.wire(a.hello_me(0, 0), True)), "now 150", short, count(CRC=1, NOT_ESTABLISHED=0), "tx -",
            "state HELLO"])
    v.case("stream_rx_decoded_unit_of_4_bytes_in_open", "3.5 step 3, 4.4: the same in OPEN", a,
           [macro(v, a), short, count(CRC=1, TRUNCATED=0), "tx -", "state OPEN"])


def resync(v):
    """Garbage, a cut frame and a lost delimiter: the stream resynchronises at the next 00 (4.4)."""
    a = link("s")
    f1, f2, f3 = (fr(a, pub(i)) for i in (1, 2, 3))
    base = [macro(v, a)]
    junk = unhx("11 22 33 00")
    assert cobs_decode_error(junk[:-1])
    v.case("stream_rx_garbage_then_frame", "4.4: garbage up to a 00 is a COBS error; the next frame is read", a,
           base + [rxb(junk), count(COBS=1), "tx -", rxb(f1), GOT[0], count(COBS=1), "state OPEN"])
    merged = unhx("AA BB") + f1
    assert cobs_decode_error(merged[:-1])
    v.case("stream_rx_garbage_in_front_of_frame", "4.4: garbage glued to a frame spoils that frame only", a,
           base + [rxb(merged), count(COBS=1), "tx -", rxb(f2), GOT[0], "tx -", "state OPEN"])
    dec = cobs_decode(f1[:-1] + f2[:-1])
    pr, me = u32(a.pr["nonce"]), u32(a.nonce)
    assert dec[0] == 0x10 and len(dec) <= 244 + 4 and u32(crc_with_prefix(pr + me, dec[:-4])) != dec[-4:]
    v.case("stream_rx_lost_delimiter", "4.4: two frames without the 00 between them: CRC, both lost; the third is read", a,
           base + [rxb(f1[:-1] + f2), count(CRC=1, COBS=0), "tx -", rxb(f3), got_msg(1, 32, 0, READING), "state OPEN"])
    cut = next(k for k in range(2, 14) if cobs_decode_error(f1[:k] + f2[:-1]))
    v.case("stream_rx_cut_frame_then_frame", "4.4: a frame cut short is lost with the one glued to it; then the stream is in step", a,
           base + [rxb(f1[:cut] + f2), count(CRC=0, COBS=1), "tx -", rxb(f3), GOT[0], "state OPEN"])
    bad = P.frame(pub(1) + bytes([1, 2, 3, 4]))
    assert u32(crc_with_prefix(pr + me, pub(1))) != bytes([1, 2, 3, 4])
    v.case("stream_rx_bad_crc_frame", "4.4, 4.3: a frame that decodes but fails the CRC is dropped", a,
           base + [rxb(bad), count(CRC=1, COBS=0), "tx -", rxb(f2), GOT[0], "state OPEN"])


def cobs_decode_error(e):
    """True when the decoder of 4.4 gives an error for e (so the frame is a COBS drop)."""
    try:
        cobs_decode(e)
    except ValueError:
        return True
    return False


def sized(a, n):
    """The frame of a best-effort PUBLISH whose packet has n bytes (3 + 1 + n - 4 payload bytes)."""
    return fr(a, pub(5, bytes((i % 250) + 1 for i in range(n - 4))))


def fmax(v):
    """Fmax = n + ceil(n/254), n = max_packet + 4 (4.4): a frame of Fmax bytes is legal, one more is FRAME_TOO_LONG."""
    for mp in (244, 20):
        a = link("s%d" % mp, max_packet=mp)
        fmax_n = mp + 4 + -(-(mp + 4) // 254)
        ok, long = sized(a, mp), sized(a, mp + 1)
        assert len(ok) - 1 == fmax_n and len(long) - 1 == fmax_n + 1
        f2 = fr(a, pub(6))
        ref = "4.4: max_packet %d, Fmax %d" % (mp, fmax_n)
        v.case("stream_rx_frame_of_fmax_%d" % mp, ref + ": a frame of exactly Fmax bytes is legal", a,
               [macro(v, a), rxb(ok), got_msg(1, 32, 0, bytes((i % 250) + 1 for i in range(mp - 4))), count(FRAME_TOO_LONG=0),
                "tx -", "state OPEN"])
        v.case("stream_rx_frame_of_fmax_plus_1_%d" % mp, ref + ": one more byte: FRAME_TOO_LONG, then in step", a,
               [macro(v, a), rxb(long), count(FRAME_TOO_LONG=1, OVERSIZE=0, COBS=0), "tx -", rxb(f2), GOT[0], "state OPEN"])
    a = link("s20", max_packet=20)
    v.case("stream_rx_long_garbage_one_drop", "4.4: bytes after the overflow are discarded up to the 00: one FRAME_TOO_LONG", a,
           [macro(v, a), rxb(b"\x01" * 100), rxb(b"\x02" * 100 + b"\x00"), count(FRAME_TOO_LONG=1), "tx -",
            rxb(fr(a, pub(6))), GOT[0], "state OPEN"])


def noncanonical(v):
    """A non-canonical frame (4.4): decoded when it fits Fmax; a frame in Fmax that decodes above max_packet is OVERSIZE."""
    a = link("s252", max_packet=252)
    for seq in range(1, 200):
        pay = bytes([0x41] * 246)
        pkt = pub(seq, pay)
        full = fr(a, pkt)
        dec = cobs_decode(full[:-1])
        if 0 not in dec and len(dec) == 254:
            break
    assert full[0] == 0xFF and len(full) == 256
    non = full[:-1] + b"\x01\x00"
    assert cobs_decode(non[:-1]) == dec and cobs_encode(dec) == full[:-1] and len(non) - 1 <= 252 + 4 + 2
    nxt = fr(a, pub(seq + 1, pay))
    v.case("stream_rx_noncanonical_frame_accepted", "4.4: FF run 01 decodes like FF run; any input the rules accept", a,
           [macro(v, a), rxb(non), got_msg(1, 32, 0, pay), count(COBS=0, CRC=0, FRAME_TOO_LONG=0), rxb(nxt),
            got_msg(1, 32, 0, pay), "state OPEN"])
    payload = bytes([0x41] * 100 + [0] + [0x42] * 148)
    big = fr(a, pub(9, payload))
    assert len(big) - 1 == 258 and cobs_decode(big[:-1])[:-4][0] == 0x10 and len(pub(9, payload)) == 253
    v.case("stream_rx_oversize_inside_fmax", "3.5 step 4: Fmax 258, a frame of 258 bytes decodes to a 253-byte packet: OVERSIZE", a,
           [macro(v, a), rxb(big), count(OVERSIZE=1, FRAME_TOO_LONG=0, COBS=0, CRC=0), "tx -", rxb(nxt),
            got_msg(1, 32, 0, pay), "state OPEN"])
