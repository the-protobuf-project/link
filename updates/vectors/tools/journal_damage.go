package main

import "fmt"

// genDamage writes the cells that a fault leaves: every byte changed by one bit, every cut length, and cells with no record.
func genDamage(f *vecfile, good []byte) {
	f.note("One bit changed in every byte of a valid record (bit = byte number modulo 8). Bytes 0 to 3 are the magic: no record here, empty. Any other byte: the magic stays and the CRC fails, torn.")
	for i := 0; i < cellLen; i++ {
		c := append([]byte{}, good...)
		c[i] ^= 1 << (i % 8)
		want := "torn"
		if i < 4 {
			want = "empty"
		}
		name := fmt.Sprintf("flip_%02d_b%d", i, i%8)
		expect(name, c, want)
		f.add("read", name, []kv{{"cell", hexU(c)}}, want)
	}
	f.note("A record cut at length L: the first L bytes were written and the rest is erased, FF (journal.md section 2, Torn writes). L below 4 leaves no whole magic: empty. L from 4 to 95: torn. L 96: the whole record, valid.")
	for l := 0; l <= cellLen; l++ {
		c := make([]byte, cellLen)
		for i := range c {
			c[i] = 0xFF
		}
		copy(c, good[:l])
		want := "torn"
		if l < 4 {
			want = "empty"
		} else if l == cellLen {
			want = "valid"
		}
		name := fmt.Sprintf("cut_%02d", l)
		f.add("read", name, []kv{{"cell", hexU(c)}}, resultOf(name, c, want))
	}
	erased := make([]byte, cellLen)
	for i := range erased {
		erased[i] = 0xFF
	}
	f.note("An erased cell: all FF.")
	f.add("read", "erased_cell", []kv{{"cell", hexU(erased)}}, expectWord("erased_cell", erased, "empty"))
	f.note("A cell of zeros: any other value than the magic is no record here.")
	zero := make([]byte, cellLen)
	f.add("read", "zero_cell", []kv{{"cell", hexU(zero)}}, expectWord("zero_cell", zero, "empty"))
	other := append([]byte{}, good...)
	copy(other, "UPJX")
	f.note("Another magic, UPJX, with a correct CRC for the bytes as they are: still no record here.")
	f.add("read", "other_magic_good_crc", []kv{{"cell", hexU(seal(other))}}, expectWord("other_magic_good_crc", other, "empty"))
	f.note("The right magic and a CRC that is the CRC of the other bytes (92 to 95 of the record zeroed): torn.")
	torn := append([]byte{}, good...)
	copy(torn[92:], []byte{0, 0, 0, 0})
	f.add("read", "crc_zero", []kv{{"cell", hexU(torn)}}, expectWord("crc_zero", torn, "torn"))
}

// expectWord checks the reading of a cell that has no fields and returns it.
func expectWord(name string, cell []byte, want string) string {
	expect(name, cell, want)
	return want
}
