"""Noise_NNpsk0_25519_ChaChaPoly_SHA256, written from the Noise Protocol Framework, revision 34.

TEST-VECTOR GENERATION ONLY. Never ships in a runtime: variable-time, slow, not reviewed for side channels.
Sections of the specification: 4 (functions), 5 (CipherState, SymmetricState, HandshakeState), 9 (psk0), 11.4 (explicit
nonces), 12.1, 12.3 and 12.5 (the 25519, ChaChaPoly and SHA256 functions). Pattern NNpsk0: "-> psk, e" then "<- e, ee".
Both ephemeral private keys, the prologue and the pre-shared key are inputs, so every byte is reproducible.

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

import hashlib
import hmac

import lk_chacha
import lk_x25519

NAME = b"Noise_NNpsk0_25519_ChaChaPoly_SHA256"
PATTERN = (("psk", "e"), ("e", "ee"))
HASHLEN = 32
DHLEN = 32
TAG = 16
MAXN = 2**64 - 1


def hash_(data):
    """HASH of section 12.5: SHA-256."""
    return hashlib.sha256(data).digest()


def hkdf(chaining_key, ikm, outputs):
    """HKDF of section 4.3 with HMAC-SHA-256: returns a tuple of two or three 32-byte values."""
    temp = hmac.new(chaining_key, ikm, hashlib.sha256).digest()
    out, prev = [], b""
    for i in range(1, outputs + 1):
        prev = hmac.new(temp, prev + bytes([i]), hashlib.sha256).digest()
        out.append(prev)
    return tuple(out)


def nonce12(n):
    """The 96-bit nonce of section 12.3: 32 zero bits, then n as 64 bits little-endian."""
    return bytes(4) + n.to_bytes(8, "little")


class CipherState:
    """Section 5.1: a key k (None when empty) and a 64-bit nonce n."""

    def __init__(self, key=None):
        """Start with the given key (or empty) and n = 0."""
        self.k, self.n = key, 0

    def has_key(self):
        """True when k is not empty."""
        return self.k is not None

    def set_nonce(self, n):
        """SetNonce (section 11.4): use n for the next call."""
        self.n = n

    def encrypt_with_ad(self, ad, plaintext):
        """EncryptWithAd: returns the plaintext as it is when k is empty; fails at nonce 2^64-1."""
        if self.k is None:
            return plaintext
        if self.n == MAXN:
            raise ValueError("nonce exhausted")
        out = lk_chacha.aead_encrypt(self.k, nonce12(self.n), ad, plaintext)
        self.n += 1
        return out

    def decrypt_with_ad(self, ad, ciphertext):
        """DecryptWithAd: ValueError on a bad tag, and then n is not incremented."""
        if self.k is None:
            return ciphertext
        if self.n == MAXN:
            raise ValueError("nonce exhausted")
        out = lk_chacha.aead_decrypt(self.k, nonce12(self.n), ad, ciphertext)
        self.n += 1
        return out


class SymmetricState:
    """Section 5.2: a CipherState, the chaining key ck and the hash h."""

    def __init__(self, protocol_name):
        """InitializeSymmetric: h is the name padded with zeros (or hashed when longer than 32 bytes)."""
        self.h = protocol_name.ljust(HASHLEN, b"\0") if len(protocol_name) <= HASHLEN else hash_(protocol_name)
        self.ck = self.h
        self.cs = CipherState()

    def mix_key(self, ikm):
        """MixKey: new chaining key and a new cipher key."""
        self.ck, temp_k = hkdf(self.ck, ikm, 2)
        self.cs = CipherState(temp_k)

    def mix_hash(self, data):
        """MixHash: h = HASH(h || data)."""
        self.h = hash_(self.h + data)

    def mix_key_and_hash(self, ikm):
        """MixKeyAndHash (pre-shared keys, section 9): ck, temp_h, temp_k = HKDF(ck, ikm, 3)."""
        self.ck, temp_h, temp_k = hkdf(self.ck, ikm, 3)
        self.mix_hash(temp_h)
        self.cs = CipherState(temp_k)

    def encrypt_and_hash(self, plaintext):
        """EncryptAndHash: encrypt with h as associated data, then mix the ciphertext into h."""
        ct = self.cs.encrypt_with_ad(self.h, plaintext)
        self.mix_hash(ct)
        return ct

    def decrypt_and_hash(self, ciphertext):
        """DecryptAndHash: decrypt with h as associated data, then mix the ciphertext into h."""
        pt = self.cs.decrypt_with_ad(self.h, ciphertext)
        self.mix_hash(ciphertext)
        return pt

    def split(self):
        """Split: two CipherStates, the first for initiator to responder."""
        k1, k2 = hkdf(self.ck, b"", 2)
        return CipherState(k1), CipherState(k2)


class Handshake:
    """Section 5.3 for NNpsk0 (psk mode of section 9: every "e" is followed by MixKey of the public key)."""

    def __init__(self, initiator, prologue, psk, e_private):
        """Initialize with the role, the prologue, the 32-byte psk and this side's ephemeral private key."""
        if len(psk) != 32 or len(e_private) != 32:
            raise ValueError("psk and ephemeral private key are 32 bytes each")
        self.initiator, self.psk, self.e, self.re = initiator, psk, e_private, None
        self.ss = SymmetricState(NAME)
        self.ss.mix_hash(prologue)
        self.index = 0
        self.ciphers = None

    def tokens(self, writing):
        """The tokens of the next message; ValueError when it is not this side's turn or the handshake is over."""
        if self.index >= len(PATTERN):
            raise ValueError("handshake is complete")
        if (self.index % 2 == 0) != (self.initiator == writing):
            raise ValueError("not this side's turn")
        return PATTERN[self.index]

    def finish(self):
        """Count the message; after the last one, Split."""
        self.index += 1
        if self.index == len(PATTERN):
            self.ciphers = self.ss.split()

    def write_message(self, payload=b""):
        """WriteMessage: returns the handshake message for the payload."""
        buf = b""
        for tok in self.tokens(True):
            if tok == "psk":
                self.ss.mix_key_and_hash(self.psk)
            elif tok == "e":
                pub = lk_x25519.public_key(self.e)
                buf += pub
                self.ss.mix_hash(pub)
                self.ss.mix_key(pub)
            elif tok == "ee":
                self.ss.mix_key(lk_x25519.x25519(self.e, self.re))
        buf += self.ss.encrypt_and_hash(payload)
        self.finish()
        return buf

    def read_message(self, message):
        """ReadMessage: returns the payload; ValueError when the message is short or its tag is wrong."""
        pos = 0
        for tok in self.tokens(False):
            if tok == "psk":
                self.ss.mix_key_and_hash(self.psk)
            elif tok == "e":
                if len(message) < DHLEN:
                    raise ValueError("message too short")
                self.re = message[:DHLEN]
                pos = DHLEN
                self.ss.mix_hash(self.re)
                self.ss.mix_key(self.re)
            elif tok == "ee":
                self.ss.mix_key(lk_x25519.x25519(self.e, self.re))
        payload = self.ss.decrypt_and_hash(message[pos:])
        self.finish()
        return payload
