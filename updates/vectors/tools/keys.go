package main

import (
	"bytes"
	"crypto/ed25519"
	"crypto/sha256"
)

// The key pair of RFC 8032 section 7.1, TEST 1. The pair is public and for tests only. The three values are
// the ones of the first line of crypto/ed25519/testdata/sign.input.gz of the Go distribution (the message is empty).
const (
	test1Seed = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
	test1Pub  = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
	test1Sig  = "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
)

// Key ids of the test keys: the range 0xFFFFFFF0 and above is for test keys only (signing.md section 3).
const (
	keyID1 = 0xFFFFFFF0 // the RFC 8032 TEST 1 key
	keyID2 = 0xFFFFFFF1 // a second key of these vectors, so that a key id can name a key that does not match
)

// signer is a test key pair and the id the device's key table gives it.
type signer struct {
	id   uint32
	priv ed25519.PrivateKey
	pub  ed25519.PublicKey
}

// newSigner builds a pair from a 32-byte seed.
func newSigner(id uint32, seed []byte) signer {
	p := ed25519.NewKeyFromSeed(seed)
	return signer{id, p, p.Public().(ed25519.PublicKey)}
}

// ed25519Sign signs msg with a test key.
func ed25519Sign(k signer, msg []byte) []byte { return ed25519.Sign(k.priv, msg) }

// testKeys makes the two keys. Key 1 is RFC 8032 TEST 1 and is checked against the RFC's public key and its signature of
// the empty message; key 2 has the seed SHA-256 of the text "tpp updates vector key 2" and is not from any standard.
func testKeys() (k1, k2 signer) {
	k1 = newSigner(keyID1, unhex(test1Seed))
	must(bytes.Equal(k1.pub, unhex(test1Pub)), "RFC 8032 TEST 1 public key differs")
	must(bytes.Equal(ed25519.Sign(k1.priv, nil), unhex(test1Sig)), "RFC 8032 TEST 1 signature differs")
	s := sha256.Sum256([]byte("tpp updates vector key 2"))
	return k1, newSigner(keyID2, s[:])
}
