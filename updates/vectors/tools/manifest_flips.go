package main

import "fmt"

// flipWant is the reason that the author expects when one bit of body byte i is changed: the step that catches the change.
// The signature covers every byte of the body, so a change that no step 2 to 5 sees is BAD_SIGNATURE (step 6).
func (g *mgen) flipWant(i int, bit uint) string {
	switch {
	case i <= 8, i >= 104: // magic, layout, flags: step 2
		return "BAD_MANIFEST"
	case i == 10: // 1 changed by one bit is never 2, so the algorithm is one the device lacks: step 3
		return "UNSUPPORTED_ALG"
	case i == 11: // target 0 becomes a nonzero value: step 3
		return "UNSUPPORTED_TARGET"
	case i >= 12 && i < 16: // image_size: a change above the slot is step 5; the size 70000 has several bits set, so it never becomes 0
		if g.bm.imageSize^(1<<(8*uint(i-12)+bit)) > g.bd.slotCap {
			return "TOO_LARGE"
		}
		return "BAD_SIGNATURE"
	case i >= 68 && i < 72: // hw_mask: clearing the bit of this board's revision is step 4
		if 8*uint(i-68)+bit == uint(g.bd.hwRev) {
			return "WRONG_HARDWARE"
		}
		return "BAD_SIGNATURE"
	case i >= 72 && i < 88:
		return "WRONG_PRODUCT"
	case i >= 88 && i < 104: // audience 0 becomes a value that is not this device's: step 4
		return "WRONG_AUDIENCE"
	}
	return "BAD_SIGNATURE" // digest, version, min_current_version, security_version
}

// flips writes the change of one bit in every byte of the body (the bit is the byte number modulo 8, so that every bit
// position is used) and of the signature. Byte 9, digest_alg, is left out: the document does not say which step refuses it.
func (g *mgen) flips() {
	body, sig := g.signed(g.bm)
	for i := 0; i < bodyLen; i++ {
		if i == 9 {
			continue
		}
		g.flipBody(fmt.Sprintf("flip_body_%03d_b%d", i, i%8), i, uint(i%8), body, sig)
	}
	for j := range sig {
		s := append([]byte{}, sig...)
		s[j] ^= 1 << (j % 8)
		g.offer(fmt.Sprintf("flip_sig_%02d_b%d", j, j%8), fmt.Sprintf("Bit %d of byte %d of the signature changed (%s): step 6.", j%8, j,
			map[bool]string{true: "R", false: "S"}[j < 32]), "BAD_SIGNATURE", body, s, g.k1.id, g.bd)
	}
}

// flipBody writes one case: bit bit of body byte i changed, the signature of the unchanged body.
func (g *mgen) flipBody(name string, i int, bit uint, body, sig []byte) {
	b := append([]byte{}, body...)
	b[i] ^= 1 << bit
	f := ""
	for _, x := range fields {
		if i >= x.off && i < x.off+x.size {
			f = x.name
		}
	}
	want := g.flipWant(i, bit)
	g.offer(name, fmt.Sprintf("Bit %d of body byte %d (%s) changed: %s.", bit, i, f, why(want)), want, b, sig, g.k1.id, g.bd)
}

// why says in words which step catches a change.
func why(want string) string {
	if want == "BAD_SIGNATURE" {
		return "no step before 6 sees it, the signature does not verify"
	}
	return "an earlier step sees it than the signature"
}

// extraFlips writes more bits of the fields whose answer depends on the bit: image_size, hw_mask and key_id.
func (g *mgen) extraFlips() {
	body, sig := g.signed(g.bm)
	for _, bit := range []uint{0, 1, 2, 3, 16, 17, 18, 19, 20, 21} {
		i := 12 + int(bit/8)
		g.flipBody(fmt.Sprintf("flip_image_size_b%02d", bit), i, bit%8, body, sig)
	}
	for _, bit := range []uint{0, 1, 2, 3, 5, 6, 7} {
		i := 68 + int(bit/8)
		g.flipBody(fmt.Sprintf("flip_hw_mask_b%02d", bit), i, bit%8, body, sig)
	}
	for _, bit := range []uint{0, 1, 2, 3, 4, 8, 16, 31} {
		want, ref := "UNKNOWN_KEY", "names no key of the table (key_id is outside the signed bytes)"
		if g.k1.id^(1<<bit) == g.k2.id {
			want, ref = "BAD_SIGNATURE", "names key 2, whose public key does not verify this signature"
		}
		g.offer(fmt.Sprintf("flip_key_id_b%02d", bit), fmt.Sprintf("Bit %d of key_id changed: it %s.", bit, ref), want, body, sig,
			g.k1.id^(1<<bit), g.bd)
	}
}
