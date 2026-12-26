"""Compares the three layers of the Noise reference with the cryptography package on random inputs.

TEST-VECTOR GENERATION ONLY. Never ships in a runtime: variable-time, slow, not reviewed for side channels.
Not part of the normal run: it needs the third-party package "cryptography" (the standard library has no X25519 or
ChaCha20-Poly1305). Layers: X25519, ChaCha20-Poly1305, and the Noise layer (HKDF, then the whole NNpsk0 handshake
and a transport message, built a second time here from the package's primitives).
Usage: python3 -I -B vectors/tools/lk_noise_cmp.py [COUNT] [SEED]   (COUNT defaults to 100)

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

import hashlib
import os
import random
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey  # noqa: E402
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305  # noqa: E402
from cryptography.hazmat.primitives.hashes import SHA256  # noqa: E402
from cryptography.hazmat.primitives.kdf.hkdf import HKDF  # noqa: E402

import lk_chacha  # noqa: E402
import lk_noise  # noqa: E402
import lk_noise_run  # noqa: E402
import lk_noise_check  # noqa: E402
import lk_x25519  # noqa: E402


def lib_pub(k):
    """Public key of private key k by the package."""
    return X25519PrivateKey.from_private_bytes(k).public_key().public_bytes_raw()


def lib_dh(k, pub):
    """X25519 shared secret by the package."""
    return X25519PrivateKey.from_private_bytes(k).exchange(X25519PublicKey.from_public_bytes(pub))


def lib_nonce(n):
    """Noise nonce for counter n."""
    return bytes(4) + n.to_bytes(8, "little")


def lib_hkdf(ck, ikm, outputs):
    """Noise HKDF as RFC 5869 HKDF-SHA256 with salt ck and empty info, by the package."""
    out = HKDF(algorithm=SHA256(), length=32 * outputs, salt=ck, info=b"").derive(ikm)
    return tuple(out[i:i + 32] for i in range(0, 32 * outputs, 32))


class Sym:
    """A second, flat SymmetricState (spec 5.2) over the package's primitives."""

    def __init__(self, name):
        """Initialise h, ck and the empty key."""
        self.h = name.ljust(32, b"\0") if len(name) <= 32 else hashlib.sha256(name).digest()
        self.ck, self.k, self.n = self.h, None, 0

    def mix_key(self, ikm):
        """MixKey."""
        self.ck, self.k = lib_hkdf(self.ck, ikm, 2)
        self.n = 0

    def mix_hash(self, d):
        """MixHash."""
        self.h = hashlib.sha256(self.h + d).digest()

    def mix_key_and_hash(self, ikm):
        """MixKeyAndHash."""
        self.ck, th, self.k = lib_hkdf(self.ck, ikm, 3)
        self.n = 0
        self.mix_hash(th)

    def seal(self, pt):
        """EncryptAndHash."""
        ct = pt if self.k is None else ChaCha20Poly1305(self.k).encrypt(lib_nonce(self.n), pt, self.h)
        self.n += 1
        self.mix_hash(ct)
        return ct


def lib_handshake(psk, prologue, ei, er):
    """Both NNpsk0 messages and the two transport keys, written from the spec's token lists with the package."""
    a, b = Sym(lk_noise.NAME), Sym(lk_noise.NAME)
    for s in (a, b):
        s.mix_hash(prologue)
    a.mix_key_and_hash(psk)  # -> psk, e
    ea, eb = lib_pub(ei), lib_pub(er)
    a.mix_hash(ea)
    a.mix_key(ea)
    m1 = ea + a.seal(b"")
    b.mix_key_and_hash(psk)  # responder reads message 1
    b.mix_hash(ea)
    b.mix_key(ea)
    b.seal(b"")
    b.mix_hash(eb)  # <- e, ee
    b.mix_key(eb)
    b.mix_key(lib_dh(er, ea))
    m2 = eb + b.seal(b"")
    return m1, m2, lib_hkdf(b.ck, b"", 2), b.h


def cmp_x25519(rnd):
    """One random X25519 comparison: public key and shared secret."""
    k1, k2 = rnd.randbytes(32), rnd.randbytes(32)
    assert lk_x25519.public_key(k1) == lib_pub(k1), "X25519 public key"
    pub = lib_pub(k2)
    assert lk_x25519.x25519(k1, pub) == lib_dh(k1, pub), "X25519 shared secret"


def cmp_chacha(rnd):
    """One random ChaCha20-Poly1305 comparison: seal, open and a refused bit flip."""
    key, nonce = rnd.randbytes(32), rnd.randbytes(12)
    aad, pt = rnd.randbytes(rnd.randrange(0, 70)), rnd.randbytes(rnd.randrange(0, 200))
    sealed = ChaCha20Poly1305(key).encrypt(nonce, pt, aad)
    assert lk_chacha.aead_encrypt(key, nonce, aad, pt) == sealed, "ChaCha20-Poly1305 seal"
    assert lk_chacha.aead_decrypt(key, nonce, aad, sealed) == pt, "ChaCha20-Poly1305 open"
    bad = bytearray(sealed)
    bad[rnd.randrange(len(bad))] ^= 1 << rnd.randrange(8)
    lk_noise_check.refuse(lambda: lk_chacha.aead_decrypt(key, nonce, aad, bytes(bad)), "bit flip")


def cmp_noise(rnd):
    """One random Noise comparison: HKDF with 2 and 3 outputs, the handshake, and a transport message."""
    ck, ikm = rnd.randbytes(32), rnd.randbytes(rnd.choice((0, 32)))
    for n in (2, 3):
        assert lk_noise.hkdf(ck, ikm, n) == lib_hkdf(ck, ikm, n), "HKDF with %d outputs" % n
    psk, pro, ei, er = rnd.randbytes(32), rnd.randbytes(rnd.randrange(0, 40)), rnd.randbytes(32), rnd.randbytes(32)
    ref = lk_noise_run.run(psk, pro, ei, er)
    m1, m2, (k1, k2), h = lib_handshake(psk, pro, ei, er)
    assert (ref["m1"], ref["m2"]) == (m1, m2), "NNpsk0 handshake messages"
    assert (ref["k_i2r"], ref["k_r2i"], ref["h"]) == (k1, k2, h), "NNpsk0 split keys and hash"
    n, pt = rnd.randrange(0, 2**32), rnd.randbytes(rnd.randrange(0, 100))
    want = ChaCha20Poly1305(k1).encrypt(lib_nonce(n), pt, b"")
    assert lk_noise_run.transport_encrypt(k1, n, pt) == want, "transport message with explicit nonce"
    assert lk_noise_run.transport_decrypt(k1, n, want) == pt, "transport open"


def main(argv):
    """Run the fixed self-check, then COUNT random rounds of every layer."""
    count = int(argv[1]) if len(argv) > 1 else 100
    seed = int(argv[2]) if len(argv) > 2 else random.SystemRandom().randrange(2**32)
    print(lk_noise_check.selfcheck())
    rnd = random.Random(seed)
    for _ in range(count):
        cmp_x25519(rnd)
        cmp_chacha(rnd)
        cmp_noise(rnd)
    print("lk_noise_cmp: %d random inputs per layer (X25519, ChaCha20-Poly1305, Noise), seed %d: all equal"
          % (count, seed))


if __name__ == "__main__":
    main(sys.argv)
