"""Self-check of the Noise reference: RFC 7748, RFC 8439 and an official Noise vector. Fails loudly.

TEST-VECTOR GENERATION ONLY. Never ships in a runtime: variable-time, slow, not reviewed for side channels.
Call selfcheck() before generating vectors; it raises AssertionError at the first difference. A failure is a finding,
never something to adjust.

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import lk_chacha  # noqa: E402
import lk_noise  # noqa: E402
import lk_noise_run  # noqa: E402
import lk_x25519  # noqa: E402

NOISE_DIR = os.path.join(os.path.dirname(HERE), "third_party", "noise")
VECTOR = "cacophony_NNpsk0_25519_ChaChaPoly_SHA256.json"
B = bytes.fromhex

# RFC 7748 section 5.2: (scalar, u, output)
X_CASES = [
    ("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4",
     "e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c",
     "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552"),
    ("4b66e9d4d1b4673c5ad22691957d6af5c11b6421e0ea01d42ca4169e7918ba0d",
     "e5210f12786811d3f4b7959d0538ae2c31dbe7106fc03c3efc4cd549c715a493",
     "95cbde9476e8907d7aade45cb4b873f88b595a68799fa152e6f8f7647aac7957"),
]
X_ITER = {1: "422c8e7a6227d7bca1350b3e2bb7279f7897b87bb6854b783c60e80311ae3079",
          1000: "684cf59ba83309552800ef566f2f4d3c1c3887c49360e3875f2eb94d99532c51"}
# RFC 7748 section 6.1
ALICE = ("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a",
         "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a")
BOB = ("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb",
       "de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f")
SHARED = "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742"
# RFC 8439 section 2.8.2
AEAD_PT = (b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, "
           b"sunscreen would be it.")
AEAD_AAD = B("50515253c0c1c2c3c4c5c6c7")
AEAD_KEY = bytes(range(0x80, 0xA0))
AEAD_NONCE = B("070000004041424344454647")
AEAD_CT = B(
    "d31a8d34648e60db7b86afbc53ef7ec2a4aded51296e08fea9e2b5a736ee62d6"
    "3dbea45e8ca9671282fafb69da92728b1a71de0a9e060b2905d6a5b67ecd3b36"
    "92ddbd7f2d778b8c9803aee328091b58fab324e4fad675945585808b4831d7bc"
    "3ff4def08e4b7a9de576d26586cec64b6116"
)
AEAD_TAG = B("1ae10b594f09e26a7e902ecbd0600691")


def check_x25519():
    """RFC 7748 sections 5.2 (two vectors, 1 and 1000 iterations) and 6.1 (Alice, Bob, shared secret)."""
    for k, u, out in X_CASES:
        assert lk_x25519.x25519(B(k), B(u)) == B(out), "RFC 7748 5.2 vector"
    k = u = lk_x25519.BASE
    for i in range(1, 1001):
        k, u = lk_x25519.x25519(k, u), k
        if i in X_ITER:
            assert k == B(X_ITER[i]), "RFC 7748 5.2 after %d iterations" % i
    for priv, pub in (ALICE, BOB):
        assert lk_x25519.public_key(B(priv)) == B(pub), "RFC 7748 6.1 public key"
    assert lk_x25519.x25519(B(ALICE[0]), B(BOB[1])) == B(SHARED), "RFC 7748 6.1 shared secret (Alice)"
    assert lk_x25519.x25519(B(BOB[0]), B(ALICE[1])) == B(SHARED), "RFC 7748 6.1 shared secret (Bob)"


def check_chacha():
    """RFC 8439 section 2.8.2: seal, open, and a flipped bit in each part is refused."""
    sealed = lk_chacha.aead_encrypt(AEAD_KEY, AEAD_NONCE, AEAD_AAD, AEAD_PT)
    assert sealed == AEAD_CT + AEAD_TAG, "RFC 8439 2.8.2 seal"
    assert lk_chacha.aead_decrypt(AEAD_KEY, AEAD_NONCE, AEAD_AAD, sealed) == AEAD_PT, "RFC 8439 2.8.2 open"
    for pos in (0, len(sealed) - 1):
        bad = bytearray(sealed)
        bad[pos] ^= 1
        refuse(lambda: lk_chacha.aead_decrypt(AEAD_KEY, AEAD_NONCE, AEAD_AAD, bytes(bad)), "flipped ciphertext or tag")
    refuse(lambda: lk_chacha.aead_decrypt(AEAD_KEY, AEAD_NONCE, b"", sealed), "wrong associated data")


def refuse(call, what):
    """Assert that call() raises ValueError."""
    try:
        call()
    except ValueError:
        return
    raise AssertionError("accepted: " + what)


def load_vector():
    """The official Noise vector for this protocol name (vectors/third_party/noise/)."""
    with open(os.path.join(NOISE_DIR, VECTOR), encoding="utf-8") as f:
        v = json.load(f)
    assert v["protocol_name"] == lk_noise.NAME.decode(), "vector is for another protocol name"
    return v


def check_noise_vector():
    """Replay the cacophony vector: handshake messages, handshake hash, then the transport messages in turn."""
    v = load_vector()
    assert v["init_prologue"] == v["resp_prologue"] and v["init_psks"] == v["resp_psks"]
    msgs = [(B(m["payload"]), B(m["ciphertext"])) for m in v["messages"]]
    got = lk_noise_run.run(B(v["init_psks"][0]), B(v["init_prologue"]), B(v["init_ephemeral"]), B(v["resp_ephemeral"]),
                       msgs[0][0], msgs[1][0])
    assert got["m1"] == msgs[0][1], "Noise vector: message 1"
    assert got["m2"] == msgs[1][1], "Noise vector: message 2"
    assert got["h"] == B(v["handshake_hash"]), "Noise vector: handshake hash"
    sent = {0: 0, 1: 0}
    for i, (pt, ct) in enumerate(msgs[2:]):
        side = i % 2  # the initiator sends first after the handshake, then they alternate
        key = got["k_i2r"] if side == 0 else got["k_r2i"]
        assert lk_noise_run.transport_encrypt(key, sent[side], pt) == ct, "Noise vector: transport message %d" % (i + 3)
        assert lk_noise_run.transport_decrypt(key, sent[side], ct) == pt, "Noise vector: open message %d" % (i + 3)
        sent[side] += 1


def check_noise_negative():
    """A wrong psk, prologue, altered message, turn or counter ends in ValueError; both messages are 48 bytes."""
    psk, pro, ei, er = bytes(32), b"p", bytes([1] * 32), bytes([2] * 32)
    ok = lk_noise_run.run(psk, pro, ei, er)
    assert len(ok["m1"]) == 48 and len(ok["m2"]) == 48, "empty payloads give 48-byte messages"
    for bad_psk, bad_pro in ((bytes([1] * 32), pro), (psk, b"q")):
        res = lk_noise.Handshake(False, bad_pro, bad_psk, er)
        refuse(lambda: res.read_message(ok["m1"]), "message 1 under a wrong psk or prologue")
    flipped = bytes([ok["m1"][0] ^ 1]) + ok["m1"][1:]
    refuse(lambda: lk_noise.Handshake(False, pro, psk, er).read_message(flipped), "altered message 1")
    ini = lk_noise.Handshake(True, pro, psk, ei)
    ini.write_message()
    refuse(lambda: ini.read_message(ok["m1"]), "message read out of turn")
    sealed = lk_noise_run.transport_encrypt(ok["k_i2r"], 0, b"x")
    refuse(lambda: lk_noise_run.transport_decrypt(ok["k_i2r"], 1, sealed), "wrong counter")


def selfcheck():
    """Run every check; raises AssertionError (or ValueError from a broken helper) at the first difference."""
    check_x25519()
    check_chacha()
    check_noise_vector()
    check_noise_negative()
    return "lk_noise_check: RFC 7748 5.2 and 6.1, RFC 8439 2.8.2, Noise NNpsk0 vector (cacophony): all equal"


if __name__ == "__main__":
    print(selfcheck())
