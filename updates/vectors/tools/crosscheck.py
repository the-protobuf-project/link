"""Cross-checks the vector files of updates/vectors with tools other than the Go generator that wrote them.

manifest.vec: every signature is verified by the OpenSSL command line, and every signature of key 1 that is meant to be good is
made again by OpenSSL and compared byte for byte (Ed25519 is deterministic). rollout.vec: every bucket is computed again by
hashlib and by openssl dgst, and the five worked values of docs/updates/rollout.md are looked up in the file. journal.vec: every
CRC and every reading of a cell is computed again by zlib and by code written here.
Usage: python3 -I crosscheck.py   (OPENSSL names the openssl program; the default is the Homebrew one)
"""
import hashlib
import os
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from journal_check import check_journal  # noqa: E402
from vecio import ERRORS, VEC, fail, lines, unhex  # noqa: E402

DOC = os.path.normpath(os.path.join(VEC, "..", "..", "docs", "updates", "rollout.md"))
OPENSSL = os.environ.get("OPENSSL", "/opt/homebrew/opt/openssl@3/bin/openssl")
SEED1 = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"


class OpenSSL:
    """The openssl command line, used with files in a folder of its own."""

    def __init__(self, tmp):
        self.tmp, self.pems = tmp, {}

    def run(self, *a):
        """Runs openssl; returns the exit code."""
        return subprocess.run([OPENSSL, *a], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode

    def file(self, name, data):
        """Writes a file of the folder and returns its path."""
        p = os.path.join(self.tmp, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def pem(self, kind, hexkey):
        """The PEM file of a key, made from the DER form (kind pub or priv)."""
        if (kind, hexkey) not in self.pems:
            der = {"pub": "302a300506032b6570032100", "priv": "302e020100300506032b657004220420"}[kind]
            d = self.file("k.der", bytes.fromhex(der + hexkey))
            p = os.path.join(self.tmp, f"{kind}{len(self.pems)}.pem")
            args = ["pkey", "-inform", "DER", "-in", d, "-out", p] + (["-pubin"] if kind == "pub" else [])
            assert self.run(*args) == 0, "openssl pkey"
            self.pems[(kind, hexkey)] = p
        return self.pems[(kind, hexkey)]

    def verify(self, pub, msg, sig):
        """True when openssl verifies sig over msg with the public key (hex)."""
        return self.run("dgst", "-verify", self.pem("pub", pub), "-signature", self.file("sig", sig), self.file("msg", msg)) == 0

    def sign(self, seed, msg):
        """The signature of msg by the private key of the seed (hex)."""
        out = os.path.join(self.tmp, "out")
        assert self.run("dgst", "-sign", self.pem("priv", seed), "-out", out, self.file("msg", msg)) == 0, "openssl sign"
        return open(out, "rb").read()

    def sha256(self, data):
        """SHA-256 by openssl dgst."""
        r = subprocess.run([OPENSSL, "dgst", "-sha256", "-binary"], input=data, stdout=subprocess.PIPE, check=True)
        return r.stdout


def check_manifest(ossl):
    """Verifies and re-signs the signatures of manifest.vec; returns the counts (the third: signatures of a length other than 64)."""
    keys, verified, resigned, odd = {}, 0, 0, 0
    for verb, nm, kv, res in lines("manifest.vec"):
        if verb == "pubkey":
            keys[int(kv["id"])] = kv["pub"]
        elif verb in ("offer", "verify"):
            body, sig = unhex(kv.get("body", kv.get("msg"))), unhex(kv["sig"])
            pub = keys.get(int(kv["key_id"])) if verb == "offer" else kv["pub"]
            want = kv["sigcheck"] if verb == "offer" else res[0]
            if pub is None:
                if want != "-":
                    fail(f"{nm}: no key and sigcheck {want}")
                continue
            if len(sig) != 64:  # openssl dgst accepts 65 bytes (it ignores the extra byte); RFC 8032 takes 64 only
                odd += 1
                if want != "FAIL":
                    fail(f"{nm}: a signature of {len(sig)} bytes must be FAIL")
                continue
            got = "OK" if ossl.verify(pub, body, sig) else "FAIL"
            verified += 1
            if got != want:
                fail(f"{nm}: openssl says {got}, the file says {want}")
            if got == "OK" and pub == keys.get(4294967280):
                resigned += 1
                if ossl.sign(SEED1, body) != sig:
                    fail(f"{nm}: openssl signs the body differently")
    return verified, resigned, odd


def bucket(ossl, salt, dev):
    """The first 8 bytes of SHA-256(salt, 0, device_id) as hex, and the bucket; hashlib and openssl must agree."""
    data = salt + b"\x00" + dev
    h = hashlib.sha256(data).digest()
    if ossl.sha256(data) != h:
        fail(f"sha256 of {data!r} differs between hashlib and openssl")
    return h[:8].hex().upper(), int.from_bytes(h[:8], "big") % 10000


def check_rollout(ossl):
    """Computes every bucket again and looks up the worked values of rollout.md; returns the counts."""
    found, base, nb, nd = {}, {}, 0, 0
    for verb, nm, kv, res in lines("rollout.vec"):
        if verb == "base":
            base = kv
        elif verb == "bucket":
            salt, dev = unhex(kv["salt"]), unhex(kv["device"])
            h8, b = bucket(ossl, salt, dev)
            nb += 1
            found[(salt, dev)] = (h8, b)
            if res != [f"hash8={h8}", f"bucket={b}"]:
                fail(f"{nm}: expected hash8={h8} bucket={b}, the file has {res}")
        elif verb == "decide":
            c = {**base, **kv}
            text = lambda s: "" if s == "-" else s  # - is the empty text
            salt = text(c["rel_id"]) if c["pol_salt"] == "-" else c["pol_salt"]
            h8, b = bucket(ossl, salt.encode(), text(c["dev_id"]).encode())
            nd += 1
            if f"bucket={b}" not in res:
                fail(f"{nm}: bucket {b} expected, the file has {res}")
    rows = 0
    for line in open(DOC):
        m = re.match(r"^\| (\S+(?: \S+)*) \| (\S+) \| ([0-9a-f]{16}) \| (\d+) \|$", line.strip())
        if m and m.group(1) != "salt":
            rows += 1
            salt = b"" if m.group(1) == "(empty)" else m.group(1).encode()
            got = found.get((salt, m.group(2).encode()))
            if got != (m.group(3).upper(), int(m.group(4))):
                fail(f"rollout.md worked value {m.groups()} is not in rollout.vec as written ({got})")
    if rows != 5:
        fail(f"rollout.md has {rows} worked values, expected 5")
    return nb, nd, rows


def main():
    """Runs the three checks, prints one line each and exits 1 when anything differs."""
    ver = subprocess.run([OPENSSL, "version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        ossl = OpenSSL(tmp)
        v, r, odd = check_manifest(ossl)
        nb, nd, rows = check_rollout(ossl)
        nj = check_journal()
    print(f"crosscheck: manifest.vec: {v} signatures verified by {ver}, {r} made again by it, byte for byte; {odd} of another length left out (openssl takes 65 bytes)")
    print(f"crosscheck: rollout.vec: {nb} bucket lines and {nd} decisions by hashlib and openssl dgst, {rows} worked values of rollout.md found")
    print(f"crosscheck: journal.vec: {nj} lines by zlib and an own reader")
    for e in ERRORS:
        print("FAIL:", e, file=sys.stderr)
    sys.exit(1 if ERRORS else 0)


main()
