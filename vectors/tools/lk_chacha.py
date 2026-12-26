"""ChaCha20, Poly1305 and AEAD_CHACHA20_POLY1305 from RFC 8439 (sections 2.1 to 2.8).

TEST-VECTOR GENERATION ONLY. Never ships in a runtime: variable-time, slow, not reviewed for side channels.
Used to build the Noise handshake and SEALED packet bytes of the Link test vectors; a runtime takes the AEAD from its
crypto library.

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

import struct

M32 = 0xFFFFFFFF
SIGMA = (0x61707865, 0x3320646E, 0x79622D32, 0x6B206574)


def rotl(v, n):
    """Rotate the 32-bit word v left by n bits."""
    return ((v << n) & M32) | (v >> (32 - n))


def quarter(s, a, b, c, d):
    """The ChaCha quarter round (RFC 8439 section 2.1) on words a, b, c, d of state s."""
    s[a] = (s[a] + s[b]) & M32
    s[d] = rotl(s[d] ^ s[a], 16)
    s[c] = (s[c] + s[d]) & M32
    s[b] = rotl(s[b] ^ s[c], 12)
    s[a] = (s[a] + s[b]) & M32
    s[d] = rotl(s[d] ^ s[a], 8)
    s[c] = (s[c] + s[d]) & M32
    s[b] = rotl(s[b] ^ s[c], 7)


def chacha20_block(key, counter, nonce):
    """One 64-byte keystream block (RFC 8439 section 2.3): 32-byte key, 32-bit counter, 12-byte nonce."""
    if len(key) != 32 or len(nonce) != 12:
        raise ValueError("ChaCha20 needs a 32-byte key and a 12-byte nonce")
    init = list(SIGMA) + list(struct.unpack("<8L", key)) + [counter & M32] + list(struct.unpack("<3L", nonce))
    s = list(init)
    for _ in range(10):
        quarter(s, 0, 4, 8, 12)
        quarter(s, 1, 5, 9, 13)
        quarter(s, 2, 6, 10, 14)
        quarter(s, 3, 7, 11, 15)
        quarter(s, 0, 5, 10, 15)
        quarter(s, 1, 6, 11, 12)
        quarter(s, 2, 7, 8, 13)
        quarter(s, 3, 4, 9, 14)
    return struct.pack("<16L", *[(x + y) & M32 for x, y in zip(s, init)])


def chacha20_xor(key, counter, nonce, data):
    """Encrypt or decrypt data with ChaCha20 (RFC 8439 section 2.4), the first block using counter."""
    out = bytearray()
    for i in range(0, len(data), 64):
        block = chacha20_block(key, counter + i // 64, nonce)
        out += bytes(x ^ y for x, y in zip(data[i:i + 64], block))
    return bytes(out)


def poly1305(key, msg):
    """The Poly1305 tag (16 bytes) of msg under the 32-byte one-time key (RFC 8439 section 2.5)."""
    r = int.from_bytes(key[:16], "little") & 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF
    s = int.from_bytes(key[16:32], "little")
    p = (1 << 130) - 5
    acc = 0
    for i in range(0, len(msg), 16):
        block = msg[i:i + 16]
        acc = (acc + int.from_bytes(block + b"\x01", "little")) * r % p
    return ((acc + s) & ((1 << 128) - 1)).to_bytes(16, "little")


def pad16(b):
    """Zero bytes that bring len(b) up to a multiple of 16 (none when it already is)."""
    return bytes((16 - len(b) % 16) % 16)


def mac_data(aad, ct):
    """The data Poly1305 authenticates in the AEAD construction (RFC 8439 section 2.8)."""
    return aad + pad16(aad) + ct + pad16(ct) + struct.pack("<QQ", len(aad), len(ct))


def aead_encrypt(key, nonce, aad, plaintext):
    """AEAD_CHACHA20_POLY1305 seal: returns ciphertext followed by the 16-byte tag."""
    otk = chacha20_block(key, 0, nonce)[:32]
    ct = chacha20_xor(key, 1, nonce, plaintext)
    return ct + poly1305(otk, mac_data(aad, ct))


def aead_decrypt(key, nonce, aad, sealed):
    """AEAD_CHACHA20_POLY1305 open: returns the plaintext, raises ValueError when the tag is wrong."""
    if len(sealed) < 16:
        raise ValueError("sealed data shorter than the tag")
    ct, tag = sealed[:-16], sealed[-16:]
    otk = chacha20_block(key, 0, nonce)[:32]
    want = poly1305(otk, mac_data(aad, ct))
    diff = 0
    for x, y in zip(want, tag):
        diff |= x ^ y
    if diff:
        raise ValueError("authentication failed")
    return chacha20_xor(key, 1, nonce, ct)
