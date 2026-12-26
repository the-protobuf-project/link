"""Checks of the security helpers against the bytes printed in spec 10.10 (and 3.7, 10.3). A failure is a finding.

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

import lk_noise
import lk_noise_run
import lk_pkt as P
import lk_seal as S
from lk_seal_flow import Flow
from lk_seal_pair import SPair
from lk_wire import unhx


def eq(got, want, what):
    """Assert that bytes got equal the spec text want."""
    want = unhx(want) if isinstance(want, str) else want
    assert got == want, "%s: got %s, spec says %s" % (what, got.hex(), want.hex())


def check_layout():
    """10.10: the HELLOs with byte 15 = 03, the prologue, the two hashes, the sizes and the headers of the packets."""
    a, b = SPair("a"), SPair("b", role="B")
    got = [a.hello_me(0, 0), b.hello_me(0, a.nonce), a.hello_me(1, b.nonce), b.hello_me(1, a.nonce)]
    for g, w in zip(got, ["00 11 44 33 22 11 00 00 00 00 F4 00 00 04 08 03 03 00",
                          "00 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 03 03 00",
                          "01 11 44 33 22 11 D4 C3 B2 A1 F4 00 00 04 08 03 03 00",
                          "01 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 03 03 00"]):
        eq(g, w, "10.10 HELLO")
    assert b.init and not a.init
    run = b.run()
    eq(run.pro, "74 70 70 2E 6C 69 6E 6B 01 01 D4 C3 B2 A1 11 F4 00 00 01 04 03 03 00 "
                "44 33 22 11 11 F4 00 00 04 08 03 03 00", "10.10 prologue")
    assert a.run().pro == run.pro and len(run.pro) == 36
    ss = lk_noise.SymmetricState(lk_noise.NAME)
    eq(ss.h, "F0B890826FB8E6584AF6948D227169C381C9ED6A4C1C90DF4B9FF454FA947F7B", "10.10 h after start")
    ss.mix_hash(run.pro)
    eq(ss.h, "2AA6B7A2C15B43942859F591D077668D96558FAC1D25036770DC00D58C954DFA", "10.10 h after the prologue")
    m1 = S.secure(0, run.payload(1))
    assert len(m1) == 53 and m1[:5] == unhx("12 03 00 01 01") and m1[5:37] == lk_noise_pub(S.E1)
    eq(S.secure(0, run.payload(2))[:5], "12 03 00 01 01", "10.10 message 2 header")
    eq(P.ack_final(0, 8, 0), "20 08 00", "10.10 AUTH ACK")
    f = Flow(b)
    setup = P.split(0, P.SETUP, 1, b"", b.setup_payload("me"), 20, True)
    eq(setup[0], "12 00 01 01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03 01 01", "10.10 SETUP inner")
    for who, flow in (("B", f), ("A", Flow(a))):
        s1, s2 = S.seal(flow.k_tx, 0, setup[0]), S.seal(flow.k_tx, 1, P.ack_final(0, 0, 1))
        assert len(s1) == 41 and len(s2) == 24, who
        eq(s1[:5], "30 00 00 00 00", "10.10 sealed SETUP header")
        eq(s2[:5], "30 01 00 00 00", "10.10 sealed ACK header")
        assert S.unseal(flow.k_tx, s1) == setup[0] and S.unseal(flow.k_tx, s2) == P.ack_final(0, 0, 1)
    assert Flow(a).k_tx == Flow(b).k_rx and Flow(a).k_rx == Flow(b).k_tx and f.k_tx == f.run.k_i2r


def lk_noise_pub(priv):
    """The public key of an ephemeral private key (RFC 7748, through lk_noise's X25519)."""
    import lk_x25519
    return lk_x25519.public_key(priv)


def check_zero():
    """The two messages with a zero e carry a good tag: a reader that skips the zero rule accepts them."""
    p = SPair("b", role="B")
    run = p.run()
    z1 = S.zero_m1(run.pro)
    res = lk_noise.Handshake(False, run.pro, S.PSK, S.E2)
    assert res.read_message(z1) == b"" and res.re == bytes(32)
    ini = lk_noise.Handshake(True, run.pro, S.PSK, S.E1)
    m1 = ini.write_message()
    assert m1 == run.m1
    z2 = S.zero_m2(run.pro, S.PSK, m1)
    ini.index = 1
    assert ini.read_message(z2) == b"" and ini.re == bytes(32)
    assert lk_noise_run.transport_decrypt(S.PSK, 0, lk_noise_run.transport_encrypt(S.PSK, 0, b"x")) == b"x"


def run():
    """Run every check of this file."""
    check_layout()
    check_zero()
