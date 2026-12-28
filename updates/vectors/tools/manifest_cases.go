package main

// accepted writes the manifests that the device takes.
func (g *mgen) accepted() {
	const A = "ACCEPTED"
	g.ok("valid", "The valid manifest: version 1.3.0.0 over the running 1.2.3.4, signed by key 1.", A, nil, nil)
	g.ok("valid_same_version_other_digest", "Equal version and another digest than the last confirmed attempt: a repair, allowed (3 step 7).", A,
		func(m *manifest) { m.ver = version{1, 2, 3, 4} }, nil)
	g.ok("valid_image_size_is_capacity", "image_size equal to slot_capacity (step 5: at most).", A, func(m *manifest) { m.imageSize = 1 << 20 }, nil)
	g.ok("valid_image_size_one", "image_size 1, the least.", A, func(m *manifest) { m.imageSize = 1 }, nil)
	g.ok("valid_security_version_is_floor", "security_version equal to the floor (step 7: not below).", A, func(m *manifest) { m.secVer = 5 }, nil)
	g.ok("valid_no_minimum", "min_current_version all zero: no minimum.", A, func(m *manifest) { m.minCur = version{} }, nil)
	g.ok("valid_running_is_minimum", "The running version equal to min_current_version (step 7: not below).", A,
		func(m *manifest) { m.minCur = version{1, 2, 3, 4} }, nil)
	g.ok("valid_audience_matches", "audience equal to the device's audience id.", A,
		func(m *manifest) { m.audience = pad16("group-a") }, func(d *device) { d.audience = pad16("group-a") })
	g.ok("valid_audience_zero_any_device", "audience all zero: any device of the product, also one that has an audience id.", A,
		nil, func(d *device) { d.audience = pad16("group-a") })
	g.ok("valid_hw_mask_all", "hw_mask with every bit set.", A, func(m *manifest) { m.hwMask = 0xFFFFFFFF }, nil)
	g.ok("valid_hw_rev_31", "The last hardware revision, 31.", A,
		func(m *manifest) { m.hwMask = 0x80000000 }, func(d *device) { d.hwRev = 31 })
	g.ok("valid_failures_four", "Four failed attempts: under the limit of five.", A, nil, func(d *device) { d.failures = 4 })
	g.ok("valid_build_higher", "Only the build is higher: 1.2.3.5 over 1.2.3.4.", A, func(m *manifest) { m.ver = version{1, 2, 3, 5} }, nil)
	g.ok("valid_revision_wins_over_build", "A higher revision with a lower build is newer: 1.2.4.0 over 1.2.3.4.", A,
		func(m *manifest) { m.ver = version{1, 2, 4, 0} }, nil)
	g.ok("valid_version_maximum", "The largest version, 255.255.65535.4294967295.", A,
		func(m *manifest) { m.ver = version{255, 255, 65535, 4294967295} }, nil)
}

// reasons writes one or more cases for every reason of manifest.md section 3, in the order of the steps.
func (g *mgen) reasons() {
	dev := func(f func(*device)) func(*device) { return f }
	g.ok("step1_attempt_active", "Step 1: another attempt has not ended.", "ATTEMPT_ACTIVE", nil, dev(func(d *device) { d.attempt = "active" }))
	g.ok("step1_trial_pending", "Step 1: the running image is not confirmed.", "TRIAL_PENDING", nil, dev(func(d *device) { d.confirmed = false }))
	g.ok("step1_too_many_failures", "Step 1: five failed attempts since the last restart.", "TOO_MANY_FAILURES", nil, dev(func(d *device) { d.failures = 5 }))
	g.ok("step1_too_many_failures_nine", "Step 1: more than five.", "TOO_MANY_FAILURES", nil, dev(func(d *device) { d.failures = 9 }))
	g.ok("step1_busy", "Step 1: the precheck hook says BUSY.", "BUSY", nil, dev(func(d *device) { d.precheck = "BUSY" }))
	g.ok("step1_battery_low", "Step 1: the precheck hook says BATTERY_LOW.", "BATTERY_LOW", nil, dev(func(d *device) { d.precheck = "BATTERY_LOW" }))
	g.ok("step2_bad_magic", "Step 2: the last byte of the magic is 2.", "BAD_MANIFEST", func(m *manifest) { m.magic = "TPPUMNF2" }, nil)
	g.ok("step2_layout_0", "Step 2: layout 0.", "BAD_MANIFEST", func(m *manifest) { m.layout = 0 }, nil)
	g.ok("step2_layout_2", "Step 2: layout 2.", "BAD_MANIFEST", func(m *manifest) { m.layout = 2 }, nil)
	g.ok("step2_flags_bit0", "Step 2: flags bit 0, reserved for block digests (manifest.md section 1).", "BAD_MANIFEST", func(m *manifest) { m.flags = 1 }, nil)
	g.ok("step2_flags_bit31", "Step 2: flags bit 31.", "BAD_MANIFEST", func(m *manifest) { m.flags = 1 << 31 }, nil)
	g.ok("step2_image_size_zero", "Step 2: image_size 0.", "BAD_MANIFEST", func(m *manifest) { m.imageSize = 0 }, nil)
	body, sig := g.signed(g.bm)
	g.offer("step2_body_107", "Step 2: a body of 107 bytes (the last byte cut).", "BAD_MANIFEST", body[:107], sig, g.k1.id, g.bd)
	g.offer("step2_body_109", "Step 2: a body of 109 bytes (a zero byte added).", "BAD_MANIFEST", append(append([]byte{}, body...), 0), sig, g.k1.id, g.bd)
	g.offer("step2_body_empty", "Step 2: no body.", "BAD_MANIFEST", nil, sig, g.k1.id, g.bd)
	g.ok("step3_sig_alg_0", "Step 3: sig_alg 0.", "UNSUPPORTED_ALG", func(m *manifest) { m.sigAlg = 0 }, nil)
	g.ok("step3_sig_alg_2", "Step 3: sig_alg 2 (ECDSA P-256), which this device's crypto does not have.", "UNSUPPORTED_ALG", func(m *manifest) { m.sigAlg = 2 }, nil)
	g.ok("step3_sig_alg_255", "Step 3: sig_alg 255.", "UNSUPPORTED_ALG", func(m *manifest) { m.sigAlg = 255 }, nil)
	g.ok("step3_target_1", "Step 3: target 1.", "UNSUPPORTED_TARGET", func(m *manifest) { m.tgt = 1 }, nil)
	g.ok("step3_target_255", "Step 3: target 255.", "UNSUPPORTED_TARGET", func(m *manifest) { m.tgt = 255 }, nil)
	g.ok("step3_no_trial_boot", "Step 3: the platform cannot boot a slot once on trial.", "UNSUPPORTED_PLATFORM", nil, dev(func(d *device) { d.trial = false }))
	g.ok("step4_wrong_product", "Step 4: the last byte of product_id differs.", "WRONG_PRODUCT", func(m *manifest) { m.product[15] ^= 1 }, nil)
	g.ok("step4_wrong_hardware", "Step 4: bit 3 of hw_mask is clear, this board is revision 3.", "WRONG_HARDWARE", func(m *manifest) { m.hwMask = 0x07 }, nil)
	g.ok("step4_hw_mask_zero", "Step 4: hw_mask 0 fits no revision.", "WRONG_HARDWARE", func(m *manifest) { m.hwMask = 0 }, nil)
	g.ok("step4_wrong_audience", "Step 4: an audience, and this device has none.", "WRONG_AUDIENCE", func(m *manifest) { m.audience = pad16("group-a") }, nil)
	g.ok("step4_other_audience", "Step 4: an audience that is not this device's.", "WRONG_AUDIENCE",
		func(m *manifest) { m.audience = pad16("group-a") }, dev(func(d *device) { d.audience = pad16("group-b") }))
	g.ok("step5_too_large", "Step 5: image_size one above slot_capacity.", "TOO_LARGE", func(m *manifest) { m.imageSize = 1<<20 + 1 }, nil)
	g.ok("step5_too_large_max", "Step 5: image_size 4294967295.", "TOO_LARGE", func(m *manifest) { m.imageSize = 0xFFFFFFFF }, nil)
	g.offer("step6_unknown_key", "Step 6: key_id 4294967295 is in no table; the signature is good.", "UNKNOWN_KEY", body, sig, 0xFFFFFFFF, g.bd)
	g.offer("step6_unknown_key_zero", "Step 6: key_id 0 is in no table.", "UNKNOWN_KEY", body, sig, 0, g.bd)
	g.offer("step6_signature_63", "Step 6: a signature of 63 bytes: a length that the algorithm does not take is BAD_SIGNATURE (platform-app.md section 2, verify).", "BAD_SIGNATURE", body, sig[:63], g.k1.id, g.bd)
	g.offer("step6_signature_65", "Step 6: a signature of 65 bytes.", "BAD_SIGNATURE", body, append(append([]byte{}, sig...), 0), g.k1.id, g.bd)
	g.offer("step6_signature_empty", "Step 6: no signature.", "BAD_SIGNATURE", body, nil, g.k1.id, g.bd)
	g.offer("step6_key_of_another_pair", "Step 6: key_id names key 2, the signature is key 1's: it does not verify.", "BAD_SIGNATURE", body, sig, g.k2.id, g.bd)
	g.offer("step6_signed_by_other_key", "Step 6: key_id names key 1, the body is signed by key 2.", "BAD_SIGNATURE", body,
		ed25519Sign(g.k2, body), g.k1.id, g.bd)
	g.ok("step7_downgrade", "Step 7: 1.2.3.3, only the build is lower.", "DOWNGRADE", func(m *manifest) { m.ver = version{1, 2, 3, 3} }, nil)
	g.ok("step7_downgrade_major", "Step 7: 0.9.9.9, the major is lower.", "DOWNGRADE", func(m *manifest) { m.ver = version{0, 9, 9, 9} }, nil)
	g.ok("step7_same_image", "Step 7: the running version and the digest of the last confirmed attempt.", "SAME_IMAGE",
		func(m *manifest) { m.ver = version{1, 2, 3, 4}; m.digest = sum256("tpp updates vector image 0") }, nil)
	g.ok("step7_security_version_low", "Step 7: security_version 4, the floor is 5.", "SECURITY_VERSION_LOW", func(m *manifest) { m.secVer = 4 }, nil)
	g.ok("step7_min_version", "Step 7: the running 1.2.3.4 is below min_current_version 1.2.3.5.", "MIN_VERSION",
		func(m *manifest) { m.minCur = version{1, 2, 3, 5} }, nil)
}
