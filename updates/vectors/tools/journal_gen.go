package main

import "fmt"

// genJournal writes journal.vec.
func genJournal() *vecfile {
	f := newFile("journal.vec", "journal")
	f.note("journal.vec: the CRC-32 and the reading of the 96-byte record (docs/updates/journal.md section 2).")
	f.note("crc: CRC-32/ISO-HDLC of the data. read: a cell of 96 bytes read as the core reads it: valid, torn (the magic UPJR and a wrong CRC), or empty (no UPJR).")
	f.note("A cut is the first bytes of a record with the rest erased (FF). newer: which of two seq values is newer (a - b modulo 2^32 below 2^31).")
	f.note("")
	for i, c := range []struct{ ref, data string }{
		{"The check value: the ASCII digits 1 to 9.", "123456789"}, {"No bytes.", ""}, {"One zero byte.", "\x00"}, {"Four zero bytes.", "\x00\x00\x00\x00"},
		{"Four bytes FF.", "\xff\xff\xff\xff"}, {"The letter a.", "a"}, {"The text of the pangram.", "The quick brown fox jumps over the lazy dog"},
	} {
		f.note(c.ref)
		name := "crc_check_value"
		if i > 0 {
			name = fmt.Sprintf("crc_%02d", i)
		}
		f.add("crc", name, []kv{{"data", hexU([]byte(c.data))}}, fmt.Sprintf("%08X", crc([]byte(c.data))))
	}
	base := baseRecord()
	good := base.encode()
	f.note("A record of 96 bytes: the CRC is over bytes 0 to 91 and sits at 92 to 95, little endian.")
	f.add("crc", "crc_record_body", []kv{{"data", hexU(good[:92])}}, fmt.Sprintf("%08X", crc(good[:92])))
	genRecords(f, base)
	genDamage(f, good)
	genClosed(f, base)
	for i, n := range [][3]uint32{{5, 4, 0}, {4, 5, 1}, {0, 4294967295, 0}, {4294967295, 0, 1}, {2147483647, 0, 0}, {2147483649, 0, 1}, {1, 4294967290, 0}} {
		f.note(fmt.Sprintf("seq %d against %d.", n[0], n[1]))
		f.add("newer", fmt.Sprintf("newer_%02d", i+1), []kv{{"a", num(n[0])}, {"b", num(n[1])}}, newer(n[0], n[1]))
	}
	return f
}

// baseRecord is a record in the state DOWNLOADING.
func baseRecord() record {
	return record{seq: 41, attempt: 0x12345678, state: 3, slot: 1, offset: 8192, size: 70000, digest: sum256("tpp updates vector image 1"),
		to: version{1, 3, 0, 0}, from: version{1, 2, 3, 4}, secVer: 6, uptime: 120, floor: 5}
}

// genRecords writes valid records of every state, and one with a distinct byte in every field.
func genRecords(f *vecfile, base record) {
	type st struct {
		state, reason uint8
		ref           string
		mod           func(*record)
	}
	for _, s := range []st{
		{2, 0, "OFFERED: no byte received.", func(r *record) { r.offset = 0 }},
		{3, 0, "DOWNLOADING.", nil},
		{4, 0, "VERIFYING: all bytes are in.", func(r *record) { r.offset = r.size }},
		{5, 0, "READY: the image tag is set from here on.", func(r *record) { r.offset, r.tag = r.size, [4]byte{0xDE, 0xAD, 0xBE, 0xEF} }},
		{6, 0, "SWITCHING with the restart already tried once (flags bit 8).", func(r *record) { r.offset, r.tag, r.flags = r.size, [4]byte{1, 2, 3, 4}, 0x100 }},
		{7, 0, "TRIAL.", func(r *record) { r.offset, r.tag = r.size, [4]byte{1, 2, 3, 4} }},
		{8, 0, "CONFIRMED with the floor raised to the security_version.", func(r *record) { r.offset, r.floor = r.size, 6 }},
		{9, 30, "ROLLED_BACK, TRIAL_RESET, the reset reason 3 in flags bits 0 to 7.", func(r *record) { r.offset, r.flags = r.size, 3 }},
		{10, 21, "FAILED, DIGEST_MISMATCH.", func(r *record) { r.offset = r.size }},
	} {
		r := base
		r.state, r.reason = s.state, s.reason
		if s.mod != nil {
			s.mod(&r)
		}
		r.seq++
		f.note(s.ref)
		c := r.encode()
		f.add("read", fmt.Sprintf("valid_state_%d", s.state), []kv{{"cell", hexU(c)}}, resultOf("valid_state", c, "valid"))
	}
	r := record{seq: 0xFFFFFFFE, attempt: 0xA1B2C3D4, state: 7, reason: 0, slot: 2, offset: 0x01020304, size: 0x05060708, to: version{200, 201, 0xABCD, 0x11223344},
		from: version{3, 4, 0x0506, 0x0708090A}, secVer: 0xCAFEBABE, uptime: 0xDEADBEEF, flags: 0x0F0E0D0C, floor: 0x10203040, tag: [4]byte{0xA0, 0xA1, 0xA2, 0xA3}}
	for i := range r.digest {
		r.digest[i] = byte(0x40 + i)
	}
	f.note("A distinct byte in every position: a field read at the wrong offset or the wrong byte order shows.")
	c := r.encode()
	f.add("read", "valid_distinct_fields", []kv{{"cell", hexU(c)}}, resultOf("valid_distinct_fields", c, "valid"))
}

// resultOf is the reading of a cell as the words of a result line.
func resultOf(name string, cell []byte, want string) string {
	fl := expect(name, cell, want)
	s := want
	for _, x := range fl {
		s += " " + x.k + "=" + x.v
	}
	return s
}
