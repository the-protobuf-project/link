"""Security vectors, the layout of spec 10.10: both sides under test, the roles by nonce, every byte to OPEN."""

from gen_sec_lib import go, la, lb, noprot
from lk_seal_pair import SPair


def layout(v):
    """10.10: A (responder) and B (initiator) to OPEN with every packet; then the roles swapped by the nonces."""
    for name, p in (("a_responder", la("la")), ("b_initiator", lb("lb"))):
        v.case("layout_%s_to_open" % name, "10.10, X3: every byte from up to OPEN, link %s under test" % p.role, p,
               [go(v, p, "open"), "tx -", noprot(), "state OPEN"])
    p = SPair("la_init", role="A", nonce=0xF1223344)
    v.case("layout_a_initiator_by_nonce", "10.3: the larger nonce is the initiator, so A with F1223344 starts the handshake", p,
           [go(v, p, "open"), "tx -", noprot(), "state OPEN"])
    p = SPair("lb_resp", role="B", nonce=0x01B2C3D4)
    v.case("layout_b_responder_by_nonce", "10.3: B with the smaller nonce 01B2C3D4 is the responder", p,
           [go(v, p, "open"), "tx -", noprot(), "state OPEN"])
