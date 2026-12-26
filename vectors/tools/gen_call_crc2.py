"""More cases of crc_binding.linkvec (spec 3.5 steps 2 to 6, 4.3, 6.5, 8.2): short units in every state, order of the checks,
a HELLO above own max_packet, the stray-HELLO limit. Called by gen_call_crc.py."""

import lk_pkt as P
from lk_out import count
from lk_wire import crc_with_prefix, u32, unhx

X1 = unhx("10 10 07 20 08 CC 21 10 90 1C")


def short_units(v, link, rxu, unit):
    """A unit under 5 bytes is a CRC drop in every state, before the state is looked at: no NOT_ESTABLISHED, no stray HELLO."""
    a = link("c")
    ref = "3.5 step 3, 4.3: a unit of 4 bytes is dropped (CRC) in state "
    hello = ["up 11223344", a.tx(a.hello_me(0, 0)), "now 150"]
    v.case("crc_unit_of_4_bytes_in_closed", ref + "CLOSED", a, [rxu(X1[:4]), count(CRC=1, NOT_ESTABLISHED=0), "tx -", "state CLOSED"])
    v.case("crc_unit_of_4_bytes_in_hello", ref + "HELLO, and it causes no stray HELLO", a,
           hello + [rxu(X1[:4]), count(CRC=1, NOT_ESTABLISHED=0), "tx -", "state HELLO"])
    v.case("crc_unit_of_4_bytes_in_established", ref + "ESTABLISHED", a,
           [v.run(a, "estab"), rxu(X1[:4]), count(CRC=1, NOT_ESTABLISHED=0, TRUNCATED=0), "tx -", "state ESTABLISHED"])
    v.case("crc_unit_of_4_bytes_hello_type_in_hello", ref + "HELLO, whatever its type bits say", a,
           hello + [rxu(unhx("00 11 01 02")), count(CRC=1, TRUNCATED=0, BAD_HELLO=0), "tx -", "state HELLO"])
    for state, steps in (("closed", []), ("hello", hello)):
        v.case("crc_unit_of_5_bytes_in_%s" % state, "3.5 steps 3, 5: 1 packet byte and 4 of trailer: not compared, TRUNCATED, "
               "no stray HELLO", a,
               steps + [rxu(X1[:1] + bytes(4)), count(TRUNCATED=1, CRC=0, NOT_ESTABLISHED=0), "tx -",
                        "state HELLO" if steps else "state CLOSED"])


def order(v, link, rxu):
    """The control byte comes before the CRC (3.5 step 2): the format first, then the type; both without any prefix."""
    a = link("c")
    pre = [v.run(a, "open")]
    for name, unit, what in (("format_and_type", "70 10 00 01 02 03 04", "format 1 with type bits 3: BAD_FORMAT, not BAD_TYPE"),
                             ("format_only", "40 10 00 01 02 03 04", "format 1: BAD_FORMAT"),
                             ("format_short", "70 10 00", "a unit of 3 bytes with format 1: BAD_FORMAT, not CRC"),
                             ("type_3", "30 10 00 01 02 03 04", "type 3, bad trailer: BAD_TYPE, not CRC")):
        got = dict(BAD_FORMAT=int(unit[0] != "3"), BAD_TYPE=int(unit[0] == "3"), CRC=0)
        v.case("crc_control_byte_first_" + name, "3.5 step 2: " + what, a, pre + [rxu(unhx(unit)), count(**got), "tx -", "state OPEN"])


def hello_size(v, link, rxu, unit):
    """A HELLO longer than own max_packet (20) is dropped, OVERSIZE, after the CRC; 20 bytes are accepted (3.4, 3.5 step 4)."""
    s = link("c20", max_packet=20)
    hello = s.hello_pr(0, 0)
    zero = bytes(8)
    assert u32(crc_with_prefix(zero, hello + bytes(3))) != bytes(4)
    v.case("crc_hello_20_bytes_accepted", "3.4: a HELLO of 20 bytes (own max_packet 20) is accepted, bytes after the 18th "
           "are ignored; reply rule", s,
           ["up 11223344", s.tx(s.hello_me(0, 0)), rxu(unit(hello + b"\x00\x00", zero)), s.tx(s.hello_me(0, s.pr["nonce"])),
            count(OVERSIZE=0, BAD_HELLO=0), "tx -", "state HELLO"])
    v.case("crc_hello_21_bytes_oversize", "3.5 step 4: a HELLO of 21 bytes is above own max_packet: OVERSIZE, nothing sent; "
           "with a bad trailer: CRC", s,
           ["up 11223344", s.tx(s.hello_me(0, 0)), rxu(unit(hello + bytes(3), zero)), count(OVERSIZE=1, BAD_HELLO=0, CRC=0), "tx -",
            rxu(hello + bytes(3) + bytes(4)), count(OVERSIZE=1, CRC=1), "tx -", "state HELLO"])


def repeat_schedule(v, link, rxu):
    """A HELLO sent for another reason (the reply rule) does not touch the repeat schedule: 500 ms after the first, then 1000 (6.5)."""
    a = link("c")
    hello = a.tx(a.hello_me(0, 0))
    v.case("crc_hello_reply_keeps_repeat_schedule", "6.5, 8.2: a HELLO sent by the reply rule at 200 ms does not move the repeat: "
           "500, then 1500", a,
           ["up 11223344", hello, "deadline 500", "now 200", rxu(a.wire(a.hello_pr(0, 0), False)), a.tx(a.hello_me(0, a.pr["nonce"])),
            "tx -", "deadline 500", "now 500", a.tx(a.hello_me(0, a.pr["nonce"])), "deadline 1500", "state HELLO"])


def stray_limit(v, link, rxu):
    """A stray-caused HELLO needs 100 ms since the last stray-caused HELLO was taken, exactly 100 is allowed (6.5); the 500 ms repeat
    is not moved by it (8.2)."""
    a = link("c")
    stray = rxu(X1 + bytes(4))
    hello = a.tx(a.hello_me(0, 0))
    v.case("crc_stray_hello_limit_100ms", "6.5, 8.2: stray DATA in HELLO: a HELLO at 50, none at 149, one at 150; the repeat "
           "stays at 500, 1500", a,
           ["up 11223344", hello, "now 50", stray, hello, "now 149", stray, "tx -", "now 150", stray, hello, "tx -", "deadline 500",
            "now 499", "tx -", "now 500", hello, "deadline 1500", count(NOT_ESTABLISHED=3), "state HELLO"])
