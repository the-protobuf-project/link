"""bad_input cases of step 5 of spec 3.5: RESERVED_FLAG, TRUNCATED, BAD_VARINT, BAD_FRAGMENT, BAD_HELLO."""

import lk_pkt as P
from gen_bad_lib import A, drop, probe_ack, probe_be
from lk_out import count, got_msg
from lk_wire import unhx

B = unhx


def variants(v, reason, ref, rows, upto="open", probe=probe_ack, each=1):
    """One case per row (name, packet bytes); each counts reason once."""
    for name, pkt in rows:
        drop(v, "%s_%s" % (reason.lower(), name), ref, A, upto, [pkt] * each, {reason: each}, probe)


def flags_truncated(v):
    """RESERVED_FLAG and TRUNCATED; the HELLO state shows that no stray HELLO follows."""
    variants(v, "RESERVED_FLAG", "3.1, 3.5 step 5: a reserved flag bit set in DATA or ACK", [
        ("data_bit2", B("14 10 00 20 01")), ("data_bit3", B("18 10 00 20 01")), ("data_ack_bit3", B("1A 10 00 20 01")),
        ("ack_bit1", B("22 10 00")), ("ack_bit2", B("24 10 00")), ("ack_bit3", B("28 10 00")),
        ("progress_status", B("21 11 00 0E")), ("final_ack_progress_bits", B("2E 10 00"))])
    h17 = A.hello_pr(0, 0)[:17]
    variants(v, "TRUNCATED", "3.2, 3.3, 3.5 step 5: the packet ends inside its fixed part or a packet varint", [
        ("data_1", B("10")), ("data_2", B("10 10")), ("frag_no_offset", B("11 10 00")),
        ("ack_frag_no_offset", B("13 10 00")), ("frag_cut_offset", B("11 10 00 80")),
        ("frag_cut_offset_2", B("11 10 00 FF 80")), ("first_no_total", B("11 10 00 00")),
        ("first_cut_total", B("11 10 00 00 80")), ("ack_1", B("20")), ("ack_2", B("20 10")),
        ("progress_no_offset", B("21 10 00")), ("progress_cut_offset", B("21 10 00 80")), ("hello_17", h17),
        ("hello_1", B("00"))])
    drop(v, "truncated_in_hello_no_stray", "3.5 step 5: a packet that fails parsing never causes a stray HELLO",
         A, "hello", [B("10 10")], dict(TRUNCATED=1, NOT_ESTABLISHED=0))
    drop(v, "reserved_flag_in_hello_no_stray", "3.5 step 5: same for RESERVED_FLAG", A, "hello",
         [B("14 10 00 20 01")], dict(RESERVED_FLAG=1, NOT_ESTABLISHED=0))


def varints(v):
    """BAD_VARINT in offset, total_len and the progress ACK offset."""
    variants(v, "BAD_VARINT", "3.2, 3.3, 3.5 step 5: a packet-level varint that is not minimal, too long or out of range", [
        ("offset_nonminimal", B("11 10 00 80 00 AA")), ("offset_4_bytes", B("11 10 00 80 80 80 01 AA")),
        ("offset_65535", B("11 10 00 FF FF 03 AA")), ("total_zero", B("11 10 00 00 00 20 AA")),
        ("total_nonminimal", B("11 10 00 00 81 00 20 AA")), ("total_65536", B("11 10 00 00 80 80 04 20 AA")),
        ("total_4_bytes", B("11 10 00 00 80 80 80 01 20 AA")), ("ack_frag_offset_nonminimal", B("13 10 00 80 00 AA")),
        ("progress_offset_0", B("21 10 00 00")), ("progress_nonminimal", B("21 10 00 81 00")),
        ("progress_65535", B("21 10 00 FF FF 03")), ("progress_4_bytes", B("21 10 00 80 80 80 01"))])


def fragments(v):
    """BAD_FRAGMENT: empty continuation, first fragment longer than total_len, overshoot against the slot."""
    drop(v, "bad_fragment_empty_continuation_ack", "3.2 rule 3: a continuation fragment carries a payload byte",
         A, "open", [B("13 10 00 0E")], dict(BAD_FRAGMENT=1), probe_ack)
    drop(v, "bad_fragment_empty_continuation_be", "3.2 rule 3, best effort", A, "open", [B("11 10 05 0E")],
         dict(BAD_FRAGMENT=1), lambda p: probe_be(p, 5))
    drop(v, "bad_fragment_first_over_total_ack", "5.4 step 6: payload longer than total_len, no seq state touched",
         A, "open", [B("13 10 00 00 02 20 AA BB CC")], dict(BAD_FRAGMENT=1), probe_ack)
    drop(v, "bad_fragment_first_over_total_be", "5.4 step 6, 5.2: last_be is not set by this drop", A, "open",
         [B("11 10 05 00 02 20 AA BB CC")], dict(BAD_FRAGMENT=1), lambda p: probe_be(p, 5))
    for ack, c, name in ((True, "13", "ack"), (False, "11", "be")):
        first, over, ok = B(c + " 10 00 00 04 20 AA BB"), B(c + " 10 00 02 CC DD EE"), B(c + " 10 00 02 CC DD")
        tail = [A.tx(P.ack_final(1, 0, 0))] if ack else []
        v.case("bad_fragment_overshoot_" + name, "6.2: offset + length above total_len is dropped; the slot stays", A,
               [v.run(A, "open"), A.rx(first), "tx -", A.rx(over), count(BAD_FRAGMENT=1), "tx -", A.rx(ok),
                got_msg(1, 32, int(ack), B("AA BB CC DD")), tail, "tx -", "state OPEN"])


def hellos(v):
    """BAD_HELLO: every field outside its range, and the HELLOs that are valid although odd."""
    ok = A.hello_pr(0, 0)
    bad = [("versions_00", dict(ver=0x00)), ("versions_01", dict(ver=0x01)), ("versions_10", dict(ver=0x10)),
           ("versions_12", dict(ver=0x12)), ("max_packet_19", dict(max_packet=19)),
           ("max_message_0", dict(max_message=0)), ("frag_window_0", dict(frag_window=0)),
           ("names_12257", dict(names=12257))]
    for name, kw in bad:
        drop(v, "bad_hello_" + name, "3.4: a field outside its range", A, "hello", [A.hello_pr(0, 0, **kw)],
             dict(BAD_HELLO=1))
    drop(v, "bad_hello_nonce_0", "3.4: my_nonce is never 0", A, "hello", [P.hello(0, 0, 0, names=3)], dict(BAD_HELLO=1))
    drop(v, "bad_hello_in_open", "8.3: an invalid HELLO is dropped in every state", A, "open",
         [A.hello_pr(0, 0, max_message=0)], dict(BAD_HELLO=1), probe_ack)
    drop(v, "bad_hello_in_closed", "3.5 step 5 comes before step 6: BAD_HELLO, not NOT_ESTABLISHED", A, None,
         [A.hello_pr(0, 0, frag_window=0)], dict(BAD_HELLO=1, NOT_ESTABLISHED=0))
    drop(v, "hello_valid_in_closed", "8.3: a valid HELLO in CLOSED is dropped (NOT_ESTABLISHED)", A, None, [ok],
         dict(NOT_ESTABLISHED=1))
    for name, kw, extra in (("flag_bits_3_1", dict(ctrl=0x06), b""), ("capability_bits", dict(caps=0xFF), b""),
                            ("extra_bytes", {}, B("DE AD")), ("newer_version", dict(ver=0x21), b"")):
        h = A.hello_pr(0, A.nonce, **kw) + extra
        v.case("hello_accepted_" + name, "3.4: a HELLO that is odd but valid is accepted: ESTABLISHED", A,
               [v.run(A, "hello"), A.rx(h), "state ESTABLISHED", A.tx(A.hello_me(1, A.pr["nonce"])),
                [A.tx(p) for p in A.setup_packets("me")], count(BAD_HELLO=0, RESERVED_FLAG=0, OVERSIZE=0),
                "tx -"])
