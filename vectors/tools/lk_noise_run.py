"""Transport messages with explicit nonces and a whole NNpsk0 run, over lk_noise.

TEST-VECTOR GENERATION ONLY. Never ships in a runtime: variable-time, slow, not reviewed for side channels.

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

import lk_noise


def transport_encrypt(key, counter, plaintext):
    """A transport message with the nonce given explicitly (section 11.4); associated data is empty."""
    cs = lk_noise.CipherState(key)
    cs.set_nonce(counter)
    return cs.encrypt_with_ad(b"", plaintext)


def transport_decrypt(key, counter, ciphertext):
    """Open a transport message sent with an explicit counter; ValueError when the tag is wrong."""
    cs = lk_noise.CipherState(key)
    cs.set_nonce(counter)
    return cs.decrypt_with_ad(b"", ciphertext)


def run(psk, prologue, e_init, e_resp, payload1=b"", payload2=b""):
    """Run both sides. Returns a dict: m1, m2, h, k_i2r (initiator sends with it), k_r2i; raises if the sides differ."""
    ini = lk_noise.Handshake(True, prologue, psk, e_init)
    res = lk_noise.Handshake(False, prologue, psk, e_resp)
    m1 = ini.write_message(payload1)
    if res.read_message(m1) != payload1:
        raise ValueError("responder read another first payload")
    m2 = res.write_message(payload2)
    if ini.read_message(m2) != payload2:
        raise ValueError("initiator read another second payload")
    a, b = ini.ciphers, res.ciphers
    if ini.ss.h != res.ss.h or a[0].k != b[0].k or a[1].k != b[1].k:
        raise ValueError("the two sides ended in different states")
    return {"m1": m1, "m2": m2, "h": ini.ss.h, "k_i2r": a[0].k, "k_r2i": a[1].k}
