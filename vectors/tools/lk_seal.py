"""Helpers for the protected-session vectors (spec 3.7, 10.3, 10.10): prologue, one handshake run, SEALED packets.

Cryptography only through lk_noise.py and lk_noise_run.py (TEST-VECTOR GENERATION ONLY); nothing is written here.

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

import lk_noise
import lk_noise_run
import lk_pkt as P
from lk_wire import u32, unhx

PSK = bytes(range(32))  # 10.10: the pre-shared key 00 01 ... 1F
WRONG = bytes(range(1, 33))  # another key, for the wrong-key cases
# Ephemeral private keys: session 1 initiator and responder (RFC 7748 6.1 Alice and Bob), then session 2.
E1 = unhx("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
E2 = unhx("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb")
E3 = bytes((7 * i + 3) & 255 for i in range(32))
E4 = bytes((11 * i + 5) & 255 for i in range(32))
SECURE = 3  # channel 0 opcode (8.5)


def prologue(ini, res, suite=1, key_id=1):
    """The 36 bytes of 10.3 from the HELLO packets of the initiator and the responder (as they sent them)."""
    def part(h):
        """my_nonce, versions, then bytes 10 to 17 of one HELLO."""
        return h[2:6] + h[1:2] + h[10:18]
    return b"tpp.link" + bytes([suite, key_id]) + part(ini) + part(res)


class Run:
    """One whole handshake of Noise_NNpsk0 with fixed keys: the two messages and the two cipher keys."""

    def __init__(self, ini, res, psk=PSK, key_id=1, suite=1, e=(E1, E2)):
        """ini and res are the HELLO packets of the two sides; e the two ephemeral private keys."""
        self.pro, self.e, self.psk = prologue(ini, res, suite, key_id), e, psk
        self.suite, self.key_id = suite, key_id
        r = lk_noise_run.run(psk, self.pro, e[0], e[1])
        self.m1, self.m2, self.h, self.k_i2r, self.k_r2i = r["m1"], r["m2"], r["h"], r["k_i2r"], r["k_r2i"]

    def payload(self, which, suite=None, key_id=None):
        """The payload of SECURE message 1 or 2: suite, key_id, then the 48 bytes of the handshake message."""
        return bytes([self.suite if suite is None else suite, self.key_id if key_id is None else key_id]) + (
            self.m1 if which == 1 else self.m2)


def secure(seq, payload):
    """A whole plain SECURE message (channel 0, opcode 3, ACKREQ)."""
    return P.data(0, SECURE, seq, payload, True)


def seal(key, counter, inner):
    """A SEALED packet: control 30, the counter, the ciphertext and the tag of the inner packet (3.7)."""
    return b"\x30" + u32(counter) + lk_noise_run.transport_encrypt(key, counter, inner)


def unseal(key, packet):
    """The inner packet of a SEALED packet (ValueError when the tag fails)."""
    return lk_noise_run.transport_decrypt(key, int.from_bytes(packet[1:5], "little"), packet[5:])


def _responder_write(pro, psk, m1):
    """The state of a responder after it has read m1 (with a good tag): used to build messages the real run cannot."""
    ss = lk_noise.SymmetricState(lk_noise.NAME)
    ss.mix_hash(pro)
    ss.mix_key_and_hash(psk)
    ss.mix_hash(m1[:32])
    ss.mix_key(m1[:32])
    ss.decrypt_and_hash(m1[32:])
    return ss


def zero_m1(pro, psk=PSK):
    """Message 1 whose e is 32 zero bytes with a good tag: only the all-zero X25519 rule (10.3) refuses it."""
    ss = lk_noise.SymmetricState(lk_noise.NAME)
    ss.mix_hash(pro)
    ss.mix_key_and_hash(psk)
    z = bytes(32)
    ss.mix_hash(z)
    ss.mix_key(z)
    return z + ss.encrypt_and_hash(b"")


def zero_m2(pro, psk, m1):
    """Message 2 whose e is 32 zero bytes with a good tag (the initiator's DH output is 32 zero bytes)."""
    ss = _responder_write(pro, psk, m1)
    z = bytes(32)
    ss.mix_hash(z)
    ss.mix_key(z)
    ss.mix_key(bytes(32))
    return z + ss.encrypt_and_hash(b"")


def flip(data, i=0, bit=1):
    """data with one bit changed (byte i; a negative i counts from the end)."""
    i %= len(data)
    return data[:i] + bytes([data[i] ^ bit]) + data[i + 1:]
