package main

// readFields reads the 108 bytes by the table of fields, whether or not step 2 would accept them: the way a codec reads each field.
func readFields(b []byte) []kv {
	must(len(b) == bodyLen, "a body of %d bytes", len(b))
	var out []kv
	for _, f := range fields {
		raw := b[f.off : f.off+f.size]
		v := ""
		switch f.name {
		case "version", "min_current_version":
			v = decVersion(raw).String()
		case "magic", "image_digest", "product_id", "audience":
			v = hexU(raw)
		case "layout", "digest_alg", "sig_alg", "target":
			v = num(raw[0])
		default:
			v = num(le.Uint32(raw))
		}
		out = append(out, kv{f.name, v})
	}
	return out
}

// fieldCases writes the reading of bodies, and the Ed25519 cases of RFC 8032.
func (g *mgen) fieldCases() {
	f := g.f
	ref := func(name, text string, m manifest) {
		f.note(text)
		f.add("fields", name, []kv{{"body", hexU(m.encode())}}, joinKV(readFields(m.encode())))
	}
	ref("fields_valid", "The valid manifest read field by field.", g.bm)
	m := manifest{magic: "TPPUMNF1", layout: 1, digestAlg: 1, sigAlg: 1, imageSize: 0x01020304, ver: version{2, 3, 0x1234, 0x12345678},
		minCur: version{255, 0, 65535, 1}, secVer: 0xDEADBEEF, hwMask: 0xCAFEBABE, flags: 0}
	for i := range m.digest {
		m.digest[i] = byte(0xA0 + i)
	}
	for i := range m.product {
		m.product[i] = byte(0x10 + i)
		m.audience[i] = byte(0xE0 + i)
	}
	ref("fields_distinct", "Every byte of the digest, the product and the audience differs, and every integer has four distinct bytes: a field read at the wrong offset or the wrong byte order shows.", m)
	m.layout, m.flags, m.imageSize, m.tgt = 2, 0xA5A5A5A5, 0, 7
	ref("fields_refused_body", "A body that step 2 refuses is still read by the table: layout 2, image_size 0, target 7, flags A5A5A5A5.", m)
}

// joinKV writes pairs as the words of a result.
func joinKV(a []kv) string {
	s := ""
	for i, x := range a {
		if i > 0 {
			s += " "
		}
		s += x.k + "=" + x.v
	}
	return s
}

// rfc writes the verify cases: RFC 8032 section 7.1 TEST 1, and the same with a bit of the signature or the message changed.
func (g *mgen) rfc() {
	f := g.f
	sig := unhex(test1Sig)
	f.note("RFC 8032 section 7.1, TEST 1: the empty message and its signature (the values of crypto/ed25519/testdata/sign.input.gz of Go).")
	f.add("verify", "rfc8032_test1", []kv{{"pub", hexU(g.k1.pub)}, {"msg", "-"}, {"sig", hexU(sig)}}, "OK")
	bad := append([]byte{}, sig...)
	bad[0] ^= 1
	f.note("The same, one bit of R changed.")
	f.add("verify", "rfc8032_test1_r_bit", []kv{{"pub", hexU(g.k1.pub)}, {"msg", "-"}, {"sig", hexU(bad)}}, "FAIL")
	f.note("The same, a message of one zero byte.")
	f.add("verify", "rfc8032_test1_other_message", []kv{{"pub", hexU(g.k1.pub)}, {"msg", "00"}, {"sig", hexU(sig)}}, "FAIL")
}
