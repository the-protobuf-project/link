package main

import "hash/crc32"

// cellLen is the length of a journal record (journal.md section 2).
const cellLen = 96

// record holds the fields of a journal record in the order of journal.md section 2.
type record struct {
	seq, attempt          uint32
	state, reason, slot   uint8
	offset, size          uint32
	digest                [32]byte
	to, from              version
	secVer, uptime, flags uint32
	floor                 uint32
	tag                   [4]byte
}

// crcBitwise is CRC-32/ISO-HDLC computed bit by bit (poly 0x04C11DB7 reflected, init and xorout 0xFFFFFFFF), the second
// implementation beside hash/crc32. Every value the generator writes is computed by both.
func crcBitwise(b []byte) uint32 {
	c := uint32(0xFFFFFFFF)
	for _, x := range b {
		c ^= uint32(x)
		for i := 0; i < 8; i++ {
			c = c>>1 ^ (0xEDB88320 & -(c & 1))
		}
	}
	return ^c
}

// crc is the CRC of bytes; the two implementations must agree.
func crc(b []byte) uint32 {
	x, y := crc32.ChecksumIEEE(b), crcBitwise(b)
	must(x == y, "the two CRC implementations differ on %x", b)
	return x
}

// encode writes the 96 bytes of a record with its magic and its CRC over bytes 0 to 91.
func (r record) encode() []byte {
	b := make([]byte, cellLen)
	copy(b, "UPJR")
	le.PutUint32(b[4:], r.seq)
	le.PutUint32(b[8:], r.attempt)
	b[12], b[13], b[14], b[15] = 1, r.state, r.reason, r.slot
	le.PutUint32(b[16:], r.offset)
	le.PutUint32(b[20:], r.size)
	copy(b[24:], r.digest[:])
	copy(b[56:], r.to.enc())
	copy(b[64:], r.from.enc())
	le.PutUint32(b[72:], r.secVer)
	le.PutUint32(b[76:], r.uptime)
	le.PutUint32(b[80:], r.flags)
	le.PutUint32(b[84:], r.floor)
	copy(b[88:], r.tag[:])
	return seal(b)
}

// seal sets the CRC of a cell from bytes 0 to 91.
func seal(b []byte) []byte {
	le.PutUint32(b[92:], crc(b[:92]))
	return b
}

// read is the reading of a cell: "empty" when the magic is not UPJR (an erased cell, or any other value: no record here),
// "torn" when the magic is right and the CRC is not or the layout is 0 (no version wrote it), else "valid" with the fields,
// whatever the layout above 1, the state and the reason (journal.md section 2, Evolution).
func read(cell []byte) (string, []kv) {
	must(len(cell) == cellLen, "a cell of %d bytes", len(cell))
	if string(cell[:4]) != "UPJR" {
		return "empty", nil
	}
	if crc(cell[:92]) != le.Uint32(cell[92:]) || cell[12] == 0 {
		return "torn", nil
	}
	return "valid", []kv{{"seq", num(le.Uint32(cell[4:]))}, {"attempt_id", num(le.Uint32(cell[8:]))}, {"layout", num(cell[12])},
		{"state", num(cell[13])}, {"reason", num(cell[14])}, {"slot", num(cell[15])}, {"offset", num(le.Uint32(cell[16:]))},
		{"size", num(le.Uint32(cell[20:]))}, {"image_digest", hexU(cell[24:56])}, {"to_version", decVersion(cell[56:]).String()},
		{"from_version", decVersion(cell[64:]).String()}, {"security_version", num(le.Uint32(cell[72:]))},
		{"uptime_s", num(le.Uint32(cell[76:]))}, {"flags", num(le.Uint32(cell[80:]))}, {"security_floor", num(le.Uint32(cell[84:]))},
		{"image_tag", hexU(cell[88:92])}}
}

// newer says which of two sequence numbers is newer: a is when a - b, modulo 2^32, is 1 to 2^31 - 1, b when b - a is. For equal
// numbers and for a difference of exactly 2^31 neither is newer (journal.md section 2): NEITHER.
func newer(a, b uint32) string {
	switch d := a - b; {
	case d == 0 || d == 1<<31:
		return "NEITHER"
	case d < 1<<31:
		return "A"
	}
	return "B"
}

// expect checks that the reading of a cell is the one the author expects.
func expect(name string, cell []byte, want string) []kv {
	got, f := read(cell)
	must(got == want, "%s: the author expects %s, the reading is %s", name, want, got)
	return f
}
