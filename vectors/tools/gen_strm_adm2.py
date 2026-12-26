"""Admission, part 2 (5.4 steps 2 to 8): ITEM after END, a second END, payload in END and grants, headers, call_id 0, ACKREQ."""

import lk_pkt as P
import lk_strm as S
from gen_strm_adm import NAMES, body
from gen_strm_lib import callee, caller, pay
from gen_strm_sc2 import Sx
from lk_wire import u16

MALFORMED, PROTOCOL = 7, "count PROTOCOL=1"
HERE = {S.ITEM: callee, S.END: callee, S.RGRANT: callee, S.RITEM: caller, S.GRANT: caller}   # who receives the kind


def refuse(s, kind, bodyb, st=MALFORMED, ch=3):
    """Steps: the peer sends this kind with this body (header and payload); the answer is the status; nothing is delivered."""
    m = s.rx(s.raw(kind, bodyb, ch))
    s.tx(P.ack_final(ch, st, m.seq))
    s.o("tx -")
    return m


def end_cases(v):
    """An ITEM after the END of its call and a second END are MALFORMED; the first END counts once (REQUEST_END)."""
    s = Sx(v, callee(2, 2))
    s.open()
    e = s.rx(s.m(S.END))
    s.o("got event REQUEST_END arg=1")
    s.answer(e)
    s.get(pay(1), MALFORMED, deliver=False)
    s.o("count REFUSED_MALFORMED=1", "tx -")
    s.reply_out()
    s.o("tx -", "state OPEN")
    s.case("adm_item_after_end", "5.4 step 8, 7.7: an ITEM after the END is MALFORMED, nothing delivered; the call goes on")
    s = Sx(v, callee(2, 2))
    s.open()
    s.get(pay(1))
    e = s.rx(s.m(S.END))
    s.o("got event REQUEST_END arg=1")
    s.answer(e)
    s.answer(s.rx(s.m(S.END)), MALFORMED)
    s.o("count REFUSED_MALFORMED=1", "tx -")
    s.reply_out()
    s.o("tx -", "state OPEN")
    s.case("adm_second_end", "5.4 step 8, 7.7: a second END is MALFORMED: one REQUEST_END only")


def with_payload(v):
    """5.4 step 5: END, GRANT and RGRANT with a payload byte are MALFORMED, with an open entry and without (step 5 before 8)."""
    for kind in (S.END, S.RGRANT, S.GRANT):
        name, mk = NAMES[kind], HERE[kind]
        for call, state in ((1, "open"), (7, "unknown")):
            s = Sx(v, mk(2, 2))
            s.open()
            refuse(s, kind, body(kind, call) + b"\xAA")
            s.o("count REFUSED_MALFORMED=1")
            s.o("state OPEN")
            s.case("adm_%s_with_payload_%s" % (name, state), "5.4 step 5, 7.1: %s with a payload byte, call %s: MALFORMED" % (name.upper(), state))
        s = Sx(v, mk(2, 2))
        s.open()
        seq = s.pseq()
        f = P.frag(3, kind, seq, 0, b"\xAA", True, 2, u16(1) + (b"\x05" if kind != S.END else b""))
        s.rx(f)
        s.tx(P.ack_final(3, MALFORMED, seq))
        s.o("count REFUSED_MALFORMED=1", "tx -", "state OPEN")
        s.case("adm_%s_first_fragment" % name, "7.1, 5.4 step 5: a first fragment whose header is %s is MALFORMED (it needs a payload byte)" % name.upper())


def short_headers(v):
    """5.4 step 5: a header that ends too early is MALFORMED (call_id cut, limit missing), not TRUNCATED; call_id 0 too."""
    for kind, cuts in ((S.ITEM, (b"", b"\x01")), (S.END, (b"", b"\x01")), (S.RITEM, (b"", b"\x01")),
                       (S.GRANT, (b"", b"\x01", b"\x01\x00")), (S.RGRANT, (b"", b"\x01", b"\x01\x00"))):
        name = NAMES[kind]
        s = Sx(v, HERE[kind](2, 2))
        s.open()
        for cut in cuts:
            refuse(s, kind, cut)
        s.o("count REFUSED_MALFORMED=%d" % len(cuts), "count TRUNCATED=0 BAD_VARINT=0", "state OPEN")
        s.case("adm_%s_header_cut" % name, "5.4 step 5, 7.1: %s with a header of %s bytes: MALFORMED each time" % (name.upper(), "/".join(str(len(c)) for c in cuts)))
        s = Sx(v, HERE[kind](2, 2))
        s.open()
        refuse(s, kind, body(kind, 0))
        s.o("count REFUSED_MALFORMED=1", "state OPEN")
        s.case("adm_%s_call_id_zero" % name, "5.4 step 5, 7.1: %s with call_id 0: MALFORMED" % name.upper())


def ackreq_missing(v):
    """5.4 step 2: a stream kind without ACKREQ (a whole packet or a first fragment) is dropped (PROTOCOL), nothing is sent, no seq is used."""
    for kind in (S.ITEM, S.END, S.RGRANT, S.RITEM, S.GRANT):
        name, mk = NAMES[kind], HERE[kind]
        s = Sx(v, mk(2, 2))
        s.open()
        s.rx(s.raw(kind, body(kind), ack=False))
        s.o("tx -", PROTOCOL, "count REFUSED_MALFORMED=0 REFUSED_UNSUPPORTED=0")
        probe = {S.ITEM: lambda: s.get(pay(1)), S.RITEM: lambda: s.get(pay(1))}.get(kind)
        if probe:
            probe()
        else:
            m = s.rx(s.raw(kind, body(kind)))
            if kind == S.END:
                s.o("got event REQUEST_END arg=1")
            s.tx(P.ack_final(3, 0, m.seq))
        s.o("tx -", "state OPEN")
        s.case("adm_%s_without_ackreq" % name, "5.4 step 2: %s without ACKREQ: PROTOCOL, no answer; the next one has the expected seq" % name.upper())
    s = Sx(v, callee(2, 2))
    s.open()
    s.rx(P.frag(3, S.ITEM, 0, 0, bytes(range(30)), False, 40, u16(1)))
    s.o("tx -", PROTOCOL, "state OPEN")
    s.case("adm_item_fragment_without_ackreq", "5.4 step 2: a best-effort first fragment of an ITEM: PROTOCOL")


def other_channel(v):
    """7.1, 7.3: the channel of a stream message is not checked: call_id decides; the seq space is that of the channel it arrives on."""
    for kind in (S.ITEM, S.END, S.RGRANT, S.RITEM, S.GRANT):
        name = NAMES[kind]
        s = Sx(v, HERE[kind](2, 2))
        s.open()
        if kind in (S.RGRANT, S.GRANT):
            for i in (1, 2):
                s.acked(s.put(pay(i)))
        s.rx(s.raw(kind, body(kind), 2, 0))
        if kind in (S.ITEM, S.RITEM):
            s.o("got %s call=1 payload=55" % name)
        elif kind == S.END:
            s.o("got event REQUEST_END arg=1")
        s.tx(P.ack_final(2, 0, 0))
        if kind in (S.RGRANT, S.GRANT):
            s.snd.grant(5)
            s.acked(s.put(pay(3)))
        s.o("tx -", "state OPEN")
        s.case("adm_%s_other_channel" % name, "7.1, 7.3: %s on channel 2 for a call of channel 3: taken, seq 0 of channel 2" % name.upper())
