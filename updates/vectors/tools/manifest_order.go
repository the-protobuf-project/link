package main

// order writes cases with two faults: the earlier step of manifest.md section 3 gives the reason. A body that is changed
// after it was signed keeps the old signature, so that its signature is bad too.
func (g *mgen) order() {
	body, sig := g.signed(g.bm)
	changed := func(f func(*manifest)) []byte { m := g.bm; f(&m); return m.encode() }
	dev := func(f func(*device)) device { d := g.bd; f(&d); return d }
	g.offer("order_1_before_2", "Steps 1 and 2: an attempt is active and the magic is wrong: step 1 decides.", "ATTEMPT_ACTIVE",
		changed(func(m *manifest) { m.magic = "TPPUMNF2" }), sig, g.k1.id, dev(func(d *device) { d.attempt = "active" }))
	g.offer("order_1_before_6", "Steps 1 and 6: BUSY and an unknown key: step 1 decides.", "BUSY", body, sig, 0xFFFFFFFF,
		dev(func(d *device) { d.precheck = "BUSY" }))
	g.offer("order_2_before_3", "Steps 2 and 3: a flag bit and sig_alg 0: step 2 decides.", "BAD_MANIFEST",
		changed(func(m *manifest) { m.flags = 1; m.sigAlg = 0 }), sig, g.k1.id, g.bd)
	g.offer("order_3_before_4_target", "Steps 3 and 4: target 1 and a wrong product: step 3 decides.", "UNSUPPORTED_TARGET",
		changed(func(m *manifest) { m.tgt = 1; m.product[0] ^= 1 }), sig, g.k1.id, g.bd)
	g.offer("order_3_before_4_alg", "Steps 3 and 4: sig_alg 2 and a wrong product: step 3 decides.", "UNSUPPORTED_ALG",
		changed(func(m *manifest) { m.sigAlg = 2; m.product[0] ^= 1 }), sig, g.k1.id, g.bd)
	g.offer("order_3_before_4_platform", "Steps 3 and 4: no trial boot and a wrong product: step 3 decides.", "UNSUPPORTED_PLATFORM",
		changed(func(m *manifest) { m.product[0] ^= 1 }), sig, g.k1.id, dev(func(d *device) { d.trial = false }))
	g.offer("order_4_before_5", "Steps 4 and 5: a wrong product and an image above the slot: step 4 decides.", "WRONG_PRODUCT",
		changed(func(m *manifest) { m.product[0] ^= 1; m.imageSize = 1<<20 + 1 }), sig, g.k1.id, g.bd)
	g.offer("order_4_before_6", "Steps 4 and 6: a wrong product and a signature that does not verify: step 4 decides.", "WRONG_PRODUCT",
		changed(func(m *manifest) { m.product[0] ^= 1 }), sig, g.k1.id, g.bd)
	g.offer("order_5_before_6", "Steps 5 and 6: an image above the slot and a signature that does not verify: step 5 decides, no signature is computed.", "TOO_LARGE",
		changed(func(m *manifest) { m.imageSize = 1<<20 + 1 }), sig, g.k1.id, g.bd)
	g.offer("order_5_before_unknown_key", "Steps 5 and 6: an image above the slot and an unknown key: step 5 decides.", "TOO_LARGE",
		changed(func(m *manifest) { m.imageSize = 1<<20 + 1 }), sig, 0xFFFFFFFF, g.bd)
	g.offer("order_6_before_7", "Steps 6 and 7: a lower version under a signature that does not verify: step 6 decides.", "BAD_SIGNATURE",
		changed(func(m *manifest) { m.ver = version{1, 0, 0, 0} }), sig, g.k1.id, g.bd)
	g.offer("order_unknown_key_before_7", "Steps 6 and 7: a lower version and an unknown key: step 6 decides.", "UNKNOWN_KEY",
		changed(func(m *manifest) { m.ver = version{1, 0, 0, 0} }), sig, 0xFFFFFFFF, g.bd)
}
