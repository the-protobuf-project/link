package main

// closed writes the cases of the points that the documents left open and now decide: digest_alg (manifest.md section 1), the order of
// the checks inside one step, and an equal version when the device has no digest to compare (section 3).
func (g *mgen) closed() {
	const ALG, TGT, PLAT = "UNSUPPORTED_ALG", "UNSUPPORTED_TARGET", "UNSUPPORTED_PLATFORM"
	dev := func(f func(*device)) func(*device) { return f }
	same := func(m *manifest) { m.ver = version{1, 2, 3, 4}; m.digest = sum256("tpp updates vector image 0") }
	g.ok("step3_digest_alg_0", "Step 3: digest_alg 0 (1 is SHA-256; any other value is UNSUPPORTED_ALG, as for sig_alg).", ALG, func(m *manifest) { m.digestAlg = 0 }, nil)
	g.ok("step3_digest_alg_2", "Step 3: digest_alg 2.", ALG, func(m *manifest) { m.digestAlg = 2 }, nil)
	g.ok("step3_digest_alg_255", "Step 3: digest_alg 255.", ALG, func(m *manifest) { m.digestAlg = 255 }, nil)
	g.ok("order_3_digest_alg_and_sig_alg", "Step 3: digest_alg 2 and sig_alg 0: both give the same reason.", ALG, func(m *manifest) { m.digestAlg, m.sigAlg = 2, 0 }, nil)
	g.ok("order_3_digest_alg_before_target", "Inside step 3: digest_alg 2 and target 1: the algorithm is listed first.", ALG, func(m *manifest) { m.digestAlg, m.tgt = 2, 1 }, nil)
	g.ok("order_3_sig_alg_before_target", "Inside step 3: sig_alg 2 and target 1.", ALG, func(m *manifest) { m.sigAlg, m.tgt = 2, 1 }, nil)
	g.ok("order_3_digest_alg_before_platform", "Inside step 3: digest_alg 2 and no trial boot.", ALG, func(m *manifest) { m.digestAlg = 2 }, dev(func(d *device) { d.trial = false }))
	g.ok("order_3_sig_alg_before_platform", "Inside step 3: sig_alg 2 and no trial boot.", ALG, func(m *manifest) { m.sigAlg = 2 }, dev(func(d *device) { d.trial = false }))
	g.ok("order_3_target_before_platform", "Inside step 3: target 1 and no trial boot: the target is listed before the platform.", TGT, func(m *manifest) { m.tgt = 1 }, dev(func(d *device) { d.trial = false }))
	g.ok("order_3_all_three", "Inside step 3: all three faults.", ALG, func(m *manifest) { m.digestAlg, m.sigAlg, m.tgt = 2, 2, 1 }, dev(func(d *device) { d.trial = false }))
	g.ok("order_3_platform_only", "Step 3: the platform alone.", PLAT, nil, dev(func(d *device) { d.trial = false }))
	g.ok("order_1_active_before_trial_pending", "Inside step 1: an attempt is active and the image is not confirmed: ATTEMPT_ACTIVE is listed first.", "ATTEMPT_ACTIVE", nil,
		dev(func(d *device) { d.attempt, d.confirmed = "active", false }))
	g.ok("order_1_trial_pending_before_failures", "Inside step 1: not confirmed and five failures.", "TRIAL_PENDING", nil, dev(func(d *device) { d.confirmed, d.failures = false, 5 }))
	g.ok("order_1_failures_before_precheck", "Inside step 1: five failures and BUSY: the counter is before the hook.", "TOO_MANY_FAILURES", nil,
		dev(func(d *device) { d.failures, d.precheck = 5, "BUSY" }))
	g.ok("order_1_active_before_battery", "Inside step 1: an active attempt and BATTERY_LOW.", "ATTEMPT_ACTIVE", nil, dev(func(d *device) { d.attempt, d.precheck = "active", "BATTERY_LOW" }))
	g.ok("order_1_all", "Inside step 1: every fault.", "ATTEMPT_ACTIVE", nil, dev(func(d *device) { d.attempt, d.confirmed, d.failures, d.precheck = "active", false, 5, "BUSY" }))
	g.ok("order_4_product_before_hardware", "Inside step 4: a wrong product and hw_mask 0.", "WRONG_PRODUCT", func(m *manifest) { m.product[0] ^= 1; m.hwMask = 0 }, nil)
	g.ok("order_4_product_before_audience", "Inside step 4: a wrong product and an audience that is not the device's.", "WRONG_PRODUCT", func(m *manifest) { m.product[0] ^= 1; m.audience = pad16("group-a") }, nil)
	g.ok("order_4_hardware_before_audience", "Inside step 4: hw_mask 0 and an audience that is not the device's.", "WRONG_HARDWARE", func(m *manifest) { m.hwMask = 0; m.audience = pad16("group-a") }, nil)
	g.ok("order_4_all", "Inside step 4: all three faults.", "WRONG_PRODUCT", func(m *manifest) { m.product[0] ^= 1; m.hwMask = 0; m.audience = pad16("group-a") }, nil)
	body, _ := g.signed(g.bm)
	g.offer("order_6_unknown_key_before_signature", "Inside step 6: key_id 4294967295 is in no table and the signature is another key's: the key is listed first.", "UNKNOWN_KEY",
		body, ed25519Sign(g.k2, body), 0xFFFFFFFF, g.bd)
	g.ok("order_7_downgrade_before_security", "Inside step 7: 1.2.3.3 and a security_version below the floor.", "DOWNGRADE", func(m *manifest) { m.ver = version{1, 2, 3, 3}; m.secVer = 4 }, nil)
	g.ok("order_7_downgrade_before_min", "Inside step 7: 1.2.3.3 and a min_current_version above the running version.", "DOWNGRADE",
		func(m *manifest) { m.ver = version{1, 2, 3, 3}; m.minCur = version{1, 2, 3, 5} }, nil)
	g.ok("order_7_same_image_before_security", "Inside step 7: the same image and a security_version below the floor.", "SAME_IMAGE", func(m *manifest) { same(m); m.secVer = 4 }, nil)
	g.ok("order_7_same_image_before_min", "Inside step 7: the same image and a min_current_version above the running version.", "SAME_IMAGE",
		func(m *manifest) { same(m); m.minCur = version{1, 2, 3, 5} }, nil)
	g.ok("order_7_security_before_min", "Inside step 7: a security_version below the floor and a min_current_version above the running version.", "SECURITY_VERSION_LOW",
		func(m *manifest) { m.secVer = 4; m.minCur = version{1, 2, 3, 5} }, nil)
	g.ok("step7_equal_no_last_digest", "Step 7: an equal version, and the device has no digest of a last confirmed attempt: nothing to compare, SAME_IMAGE.", "SAME_IMAGE",
		func(m *manifest) { m.ver = version{1, 2, 3, 4} }, dev(func(d *device) { d.last = nil }))
	g.ok("step7_equal_last_digest_other_version", "Step 7: an equal version, another digest, and the last confirmed attempt was of version 1.2.3.3, not the running one: its digest says nothing of the running image, SAME_IMAGE.", "SAME_IMAGE",
		func(m *manifest) { m.ver = version{1, 2, 3, 4} }, dev(func(d *device) { d.lastVer = version{1, 2, 3, 3} }))
	g.ok("step7_equal_no_digest_before_security", "Inside step 7: an equal version with no digest to compare and a security_version below the floor: SAME_IMAGE first.", "SAME_IMAGE",
		func(m *manifest) { m.ver = version{1, 2, 3, 4}; m.secVer = 4 }, dev(func(d *device) { d.last = nil }))
	g.ok("valid_higher_version_no_last_digest", "A higher version needs no digest to compare: no last confirmed attempt is fine.", "ACCEPTED", nil, dev(func(d *device) { d.last = nil }))
}
