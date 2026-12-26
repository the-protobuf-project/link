"""X25519 from RFC 7748 section 5 (the Montgomery ladder, Python integers).

TEST-VECTOR GENERATION ONLY. Never ships in a runtime: variable-time, slow, not reviewed for side channels.
Used to build the Noise handshake bytes of the Link test vectors; a runtime takes X25519 from its crypto library.

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

P = 2**255 - 19
A24 = 121665
BASE = bytes([9]) + bytes(31)


def decode_scalar(k):
    """Clamp a 32-byte scalar (RFC 7748 decodeScalar25519) and return it as an integer."""
    if len(k) != 32:
        raise ValueError("X25519 scalar must be 32 bytes")
    b = bytearray(k)
    b[0] &= 248
    b[31] &= 127
    b[31] |= 64
    return int.from_bytes(b, "little")


def decode_u(u):
    """Decode a 32-byte u-coordinate: the top bit is masked, values of p and above are taken modulo p."""
    if len(u) != 32:
        raise ValueError("X25519 u-coordinate must be 32 bytes")
    b = bytearray(u)
    b[31] &= 127
    return int.from_bytes(b, "little") % P


def cswap(swap, a, b):
    """Swap a and b when swap is 1 (plain branch: this code is not constant time)."""
    return (b, a) if swap else (a, b)


def x25519(k, u):
    """X25519(k, u) of RFC 7748 section 5: both arguments and the result are 32 bytes."""
    kk = decode_scalar(k)
    x1 = decode_u(u)
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in range(254, -1, -1):
        kt = (kk >> t) & 1
        swap ^= kt
        x2, x3 = cswap(swap, x2, x3)
        z2, z3 = cswap(swap, z2, z3)
        swap = kt
        a = (x2 + z2) % P
        aa = a * a % P
        b = (x2 - z2) % P
        bb = b * b % P
        e = (aa - bb) % P
        c = (x3 + z3) % P
        d = (x3 - z3) % P
        da = d * a % P
        cb = c * b % P
        x3 = pow(da + cb, 2, P)
        z3 = x1 * pow(da - cb, 2, P) % P
        x2 = aa * bb % P
        z2 = e * (aa + A24 * e) % P
    x2, x3 = cswap(swap, x2, x3)
    z2, z3 = cswap(swap, z2, z3)
    return (x2 * pow(z2, P - 2, P) % P).to_bytes(32, "little")


def public_key(k):
    """The public key of private key k: X25519(k, 9)."""
    return x25519(k, BASE)
