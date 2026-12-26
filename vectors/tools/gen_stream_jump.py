"""The stream binding after a silence of 2^31 ms or more (spec 13, 4.4): the extra 00 in front of the first frame after the jump."""

import lk_pkt as P
from gen_stream_lib import READING, link, macro, txf
from lk_jumps import JUMPS
from lk_out import publish


def jumps(v):
    """A frame taken after the jump has the extra 00 (the previous frame is 100 ms or more in the past, also when the jump is
    2^32 + 50 ms and a u32 would say 50); the gap counts from that frame on: 99 ms no 00, 100 ms the 00."""
    a = link("s")
    own = [P.data(1, P.PUBLISH, i, P.h_publish(32) + READING) for i in range(3)]
    for tag, j, text in JUMPS:
        v.case("stream_jump_%s_first_frame_has_00" % tag, "4.4, 13: the first frame after %s has the 00" % text, a,
               [macro(v, a), "now %d" % j, publish(1, 32, 0, READING), txf(a, own[0], True), "tx -",
                "now %d" % (j + 99), publish(1, 32, 0, READING), txf(a, own[1]), "now %d" % (j + 199),
                publish(1, 32, 0, READING), txf(a, own[2], True), "tx -", "state OPEN"])
    h0 = a.hello_me(0, 0)
    for tag, j, text in JUMPS:
        v.case("stream_jump_%s_hello_repeat_has_00" % tag, "4.4, 13, 8.2: a link in HELLO: the first frame after %s has the 00" % text,
               a, ["up 11223344", txf(a, h0, True), "deadline 500", "now %d" % j, txf(a, h0, True), "tx -",
                   "deadline %d" % (j + 1000), "state HELLO"])
