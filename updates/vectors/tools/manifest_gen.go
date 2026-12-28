package main

import "crypto/ed25519"

// mgen holds what the manifest cases are built from.
type mgen struct {
	f      *vecfile
	k1, k2 signer
	keys   map[uint32]ed25519.PublicKey
	bm     manifest // the valid manifest
	bd     device   // the device that accepts it
}

// genManifest writes manifest.vec.
func genManifest() *vecfile {
	k1, k2 := testKeys()
	g := &mgen{f: newFile("manifest.vec", "manifest"), k1: k1, k2: k2,
		keys: map[uint32]ed25519.PublicKey{k1.id: k1.pub, k2.id: k2.pub}}
	prod := pad16("tpp-updates-test")
	last := sum256("tpp updates vector image 0")
	g.bm = manifest{magic: "TPPUMNF1", layout: 1, digestAlg: 1, sigAlg: 1, imageSize: 70000, digest: sum256("tpp updates vector image 1"),
		ver: version{1, 3, 0, 0}, minCur: version{1, 2, 0, 0}, secVer: 6, hwMask: 0x0A, product: prod}
	g.bd = device{product: prod, hwRev: 3, slotCap: 1 << 20, floor: 5, running: version{1, 2, 3, 4}, last: &last, lastVer: version{1, 2, 3, 4},
		algs: "1", trial: true, attempt: "none", confirmed: true, precheck: "OK"}
	g.header()
	g.accepted()
	g.reasons()
	g.order()
	g.closed()
	g.versions()
	g.flips()
	g.extraFlips()
	g.fieldCases()
	g.rfc()
	return g.f
}

// header writes the key table and the device that the cases start from.
func (g *mgen) header() {
	f := g.f
	f.note("manifest.vec: the device's checks on an offered manifest (docs/updates/manifest.md sections 1, 3 and 5).")
	f.note("Signatures are Ed25519. Key 1 is the RFC 8032 section 7.1 TEST 1 pair (public, tests only); key 2 is made for this file.")
	f.raw("pubkey", []kv{{"id", num(g.k1.id)}, {"alg", "1"}, {"pub", hexU(g.k1.pub)}})
	f.raw("pubkey", []kv{{"id", num(g.k2.id)}, {"alg", "1"}, {"pub", hexU(g.k2.pub)}})
	f.note("The device of every case, except for the facts that a case lists after its own fields:")
	f.raw("device", g.bd.kvs())
	f.note("")
}

// signed encodes a manifest and signs the body with key 1.
func (g *mgen) signed(m manifest) (body, sig []byte) {
	body = m.encode()
	return body, ed25519.Sign(g.k1.priv, body)
}

// offer writes one case. want is the answer the author expects; the model of manifest_model.go must give the same.
func (g *mgen) offer(name, ref, want string, body, sig []byte, keyID uint32, d device) {
	got := d.check(body, sig, keyID, g.keys)
	must(got == want, "%s: the author expects %s, the model gives %s", name, want, got)
	sc := "-"
	if pub, ok := g.keys[keyID]; ok {
		sc = map[bool]string{true: "OK", false: "FAIL"}[ed25519.Verify(pub, body, sig)]
	}
	g.f.note(ref)
	args := append([]kv{{"body", hexU(body)}, {"sig", hexU(sig)}, {"key_id", num(keyID)}, {"sigcheck", sc}}, d.diff(g.bd)...)
	g.f.add("offer", name, args, want)
}

// ok writes a case on a valid signature of key 1: mod changes the manifest, dev the device.
func (g *mgen) ok(name, ref, want string, mod func(*manifest), dev func(*device)) {
	m, d := g.bm, g.bd
	if mod != nil {
		mod(&m)
	}
	if dev != nil {
		dev(&d)
	}
	body, sig := g.signed(m)
	g.offer(name, ref, want, body, sig, g.k1.id, d)
}
