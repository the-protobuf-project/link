"""bad_input cases of step 6 of spec 3.5 (state), HELLO rules and the sequence rules of spec 5."""

import lk_pkt as P
from gen_bad_lib import A, drop, probe_ack, probe_be, pub
from lk_out import count, got_msg
from lk_wire import unhx

B = unhx
NOT_EST = dict(NOT_ESTABLISHED=1)


def not_established(v):
    """Step 6: DATA and ACK in CLOSED and HELLO, the stray rule, and the closing time after a local close."""
    kinds = [("data", pub(0, True)), ("data_ch0", P.data(0, P.PING, 0, b"", True)),
             ("data_absent_channel", pub(0, True, ch=9)), ("ack", P.ack_final(1, 0, 0))]
    for name, pkt in kinds:
        drop(v, "not_established_closed_" + name, "3.5 step 6, 8.3: CLOSED drops and sends nothing", A, None,
             [pkt], NOT_EST)
        v.case("stray_hello_" + name, "3.5 step 6, 8.2: in HELLO the packet is dropped and a HELLO is sent", A,
               [v.run(A, "hello"), A.rx(pkt), count(NOT_ESTABLISHED=1), A.tx(A.hello_me(0, 0)), "tx -",
                "state HELLO"])
    steps = [v.run(A, "hello")]
    for t in (0, 99, 100, 199, 200):
        steps += ["now %d" % t] if t else []
        steps += [A.rx(pub(0, True))] + ([A.tx(A.hello_me(0, 0))] if t in (0, 100, 200) else []) + ["tx -"]
    v.case("stray_hello_rate", "6.5, 8.2: stray HELLOs: the first at once, then one per 100 ms (100 yes, 99 no)", A,
           steps + [count(NOT_ESTABLISHED=5), "deadline 500", "state HELLO"])
    steps = [v.run(A, "hello"), "deadline 500"]
    for t, nxt in ((500, 1500), (1500, 3500), (3500, 7500), (7500, 11500), (11500, 15500)):
        steps += ["now %d" % t, A.tx(A.hello_me(0, 0)), "tx -", "deadline %d" % nxt]
    v.case("hello_repeat_schedule", "8.2: repeats after 500, 1000, 2000, 4000, 4000 ms from the moment taken", A, steps)
    v.case("closing_drops_everything", "8.5: after a local close only the CLOSE can be returned", A,
           [v.run(A, "open"), "close reason=0 -> OK", "state CLOSED", A.rx(pub(0, True)), count(NOT_ESTABLISHED=1),
            A.tx(P.data(0, P.CLOSE, 0, b"\x00")), "tx -", count(SESSIONS_LOST=1), "state CLOSED"])


def hello_rules(v):
    """Own nonce, incompatible version."""
    own = A.hello_me(0, 0)
    new = 0x55667788
    v.case("hello_own_nonce_in_hello", "8.2 step 1: own nonce is BAD_HELLO, the nonce is replaced, nothing is sent", A,
           [v.run(A, "hello"), "nonce %08X" % new, A.rx(own), count(BAD_HELLO=1), "tx -", "state HELLO",
            "now 500", A.tx(A.hello_me(0, 0).replace(P.u32(A.nonce), P.u32(new), 1)), "tx -", "deadline 1500"])
    drop(v, "hello_own_nonce_in_open", "8.2 step 1: a reflected HELLO is dropped in OPEN, nothing is sent", A, "open",
         [A.hello_me(1, A.pr["nonce"])], dict(BAD_HELLO=1), probe_ack)
    drop(v, "hello_own_nonce_in_estab", "8.2 step 1 comes before the restart test", A, "estab",
         [A.hello_me(0, 0)], dict(BAD_HELLO=1))
    inc = A.hello_pr(0, 0, ver=0x22)
    v.case("hello_incompatible_version", "8.2 step 3, 8.4: one reply and one event per incompatible nonce", A,
           [v.run(A, "hello"), A.rx(inc), "got event INCOMPATIBLE_VERSION", A.tx(A.hello_me(0, 0)), "tx -",
            A.rx(inc), "tx -", "state HELLO"])


def sequence(v):
    """STALE_SEQ, GAP and NO_SLOT in OPEN: acknowledged space, best-effort space, fragments."""
    ack = lambda s: pub(s, True)
    drop(v, "stale_seq_ack_ahead", "5.2: d = 5 is ahead, dropped", A, "open", [ack(5)], dict(STALE_SEQ=1), probe_ack)
    drop(v, "stale_seq_ack_behind", "5.2: d = 200 is old, dropped", A, "open", [ack(200)], dict(STALE_SEQ=1), probe_ack)
    drop(v, "stale_seq_ack_255_unfinished", "5.2: d = 255 with nothing finished is dropped", A, "open", [ack(255)],
         dict(STALE_SEQ=1), probe_ack)
    v.case("duplicate_ack_repeats_final_ack", "5.2, 15: d = 255 after a finished message repeats the ACK; counted STALE_SEQ", A,
           [v.run(A, "open"), A.rx(ack(0)), got_msg(1, 32, 1, b"\x01"), A.tx(P.ack_final(1, 0, 0)), A.rx(ack(0)),
            A.tx(P.ack_final(1, 0, 0)), "tx -", count(STALE_SEQ=1), "state OPEN"])
    v.case("stale_seq_be_window", "5.2: 15 behind is stale, 16 behind is accepted again", A,
           [v.run(A, "open"), A.rx(pub(7)), got_msg(1, 32, 0, b"\x01"), A.rx(pub(7)), count(STALE_SEQ=1),
            A.rx(pub(248)), count(STALE_SEQ=2), "tx -", A.rx(pub(247)), got_msg(1, 32, 0, b"\x01"),
            count(STALE_SEQ=2), "tx -", "state OPEN"])
    v.case("stale_seq_be_wrap", "15 seq wrap: 255 then 0 accepted, a late 255 is stale", A,
           [v.run(A, "open"), A.rx(pub(255)), got_msg(1, 32, 0, b"\x01"), A.rx(pub(0)), got_msg(1, 32, 0, b"\x01"),
            A.rx(pub(255)), count(STALE_SEQ=1), "tx -", "state OPEN"])
    v.case("be_refusal_still_sets_last_be", "5.2: last_be is set whatever happens afterwards (a refusal)", A,
           [v.run(A, "estab"), A.rx(pub(3)), count(REFUSED_NOT_OPEN=1), "tx -", A.rx(pub(3)),
            count(REFUSED_NOT_OPEN=1, STALE_SEQ=1), "tx -", "state ESTABLISHED"])
    for ack_, c, tag in ((True, "13", "ack"), (False, "11", "be")):
        f1, dup, over, rest = (B(c + " 10 00 00 06 20 AA BB CC"), B(c + " 10 00 01 BB CC DD"),
                               B(c + " 10 00 03 DD EE FF"), B(c + " 10 00 05 EE FF"))
        tail = [A.tx(P.ack_final(1, 0, 0))] if ack_ else []
        v.case("stale_seq_fragment_duplicates_" + tag, "6.2: a repeat or an overlap below next_offset is STALE_SEQ", A,
               [v.run(A, "open"), A.rx(f1), A.rx(f1), count(STALE_SEQ=1), "tx -", A.rx(dup), count(STALE_SEQ=2),
                "tx -", A.rx(over), got_msg(1, 32, int(ack_), B("AA BB CC DD EE FF")), tail, "tx -"])
        if ack_:
            v.case("gap_ack", "6.2: offset above next_offset is GAP; both RELIABLE, no progress ACK; the slot stays", A,
                   [v.run(A, "open"), A.rx(f1), A.rx(rest), count(GAP=1), "tx -", A.rx(over),
                    got_msg(1, 32, 1, B("AA BB CC DD EE FF")), tail, "tx -", "state OPEN"])
        else:
            v.case("gap_be_frees_slot", "6.2: a best-effort gap frees the slot; the next fragment finds none", A,
                   [v.run(A, "open"), A.rx(f1), A.rx(rest), count(GAP=1), A.rx(over), count(GAP=1, NO_SLOT=1),
                    "tx -", "state OPEN"])
    drop(v, "no_slot_be_continuation", "6.2: a best-effort continuation with no slot", A, "open",
         [B("11 10 00 03 DD EE FF")], dict(NO_SLOT=1), probe_be)
    drop(v, "no_slot_be_other_seq", "6.2: a slot matches only when seq is equal", A, "open",
         [B("11 10 00 00 06 20 AA BB CC"), B("11 10 01 03 DD EE FF")], dict(NO_SLOT=1), None)
    v.case("no_slot_be_new_seq_frees_slot", "5.2: an accepted best-effort seq frees the old slot", A,
           [v.run(A, "open"), A.rx(B("11 10 00 00 06 20 AA BB CC")), A.rx(pub(1)), got_msg(1, 32, 0, b"\x01"),
            A.rx(B("11 10 00 03 DD EE FF")), count(NO_SLOT=1), "tx -", "state OPEN"])
