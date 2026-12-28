package main

import (
	"fmt"
	"strings"
)

// cellWith is a valid cell of the base record with seq and state set; patch may change bytes of the 92 before the CRC is set again.
func cellWith(base record, seq uint32, state uint8, patch func([]byte)) []byte {
	r := base
	r.seq, r.state = seq, state
	b := r.encode()
	if patch != nil {
		patch(b)
		seal(b)
	}
	return b
}

// genClosed writes the readings of cells with a layout or a state that the reader does not know, the comparison of equal seq and of
// a difference of 2^31, the newest record of a log, and the state the core works with (journal.md section 2).
func genClosed(f *vecfile, base record) {
	f.note("A cell with the right magic and CRC and a layout above 1 is read by the fields of layout 1; layout 0 was never written by any version, so it is torn; a state or a reason that the reader does not know is read as the number it is.")
	layout := func(n byte) func([]byte) { return func(b []byte) { b[12] = n } }
	for _, n := range []byte{2, 255} {
		c := cellWith(base, 42, 3, layout(n))
		f.add("read", fmt.Sprintf("read_layout_%d", n), []kv{{"cell", hexU(c)}}, resultOf("layout", c, "valid"))
	}
	c0 := cellWith(base, 42, 3, layout(0))
	f.add("read", "read_layout_0", []kv{{"cell", hexU(c0)}}, expectWord("layout_0", c0, "torn"))
	var states [][]byte
	for _, n := range []uint8{0, 1, 11, 255} {
		c := cellWith(base, 42, n, nil)
		states = append(states, c)
		f.add("read", fmt.Sprintf("read_state_%d", n), []kv{{"cell", hexU(c)}}, resultOf("state", c, "valid"))
	}
	cr := cellWith(base, 42, 9, func(b []byte) { b[14] = 200 })
	f.add("read", "read_reason_200", []kv{{"cell", hexU(cr)}}, resultOf("reason", cr, "valid"))
	f.note("The state and the reason that the core works with: a state outside 2 to 10 is FAILED (10) with reason STORE_ERROR (25); the others as written. Only valid cells are given.")
	eff := func(name string, c []byte) { f.add("effective", name, []kv{{"cell", hexU(c)}}, effective(c)) }
	for i, n := range []uint8{0, 1, 11, 255} {
		eff(fmt.Sprintf("effective_state_%d", n), states[i])
	}
	eff("effective_reason_200", cr)
	for _, s := range []struct {
		n, reason uint8
	}{{2, 0}, {3, 0}, {7, 0}, {9, 30}, {10, 21}} {
		c := cellWith(base, 42, s.n, func(b []byte) { b[14] = s.reason })
		eff(fmt.Sprintf("effective_state_%d_reason_%d", s.n, s.reason), c)
	}
	eff("effective_layout_2_state_7", cellWith(base, 42, 7, layout(2)))
	eff("effective_layout_2_state_12", cellWith(base, 42, 12, layout(2)))
	f.note("Two seq values: equal numbers and a difference of exactly 2^31 are neither newer (journal.md section 2).")
	for i, n := range [][2]uint32{{5, 5}, {0, 0}, {4294967295, 4294967295}, {2147483648, 0}, {0, 2147483648}, {5, 2147483653}, {4294967295, 2147483647}} {
		f.add("newer", fmt.Sprintf("newer_neither_%02d", i+1), []kv{{"a", num(n[0])}, {"b", num(n[1])}}, newer(n[0], n[1]))
	}
	f.add("newer", "newer_2_31_minus_1", []kv{{"a", "2147483647"}, {"b", "0"}}, newer(2147483647, 0))
	f.add("newer", "newer_2_31_plus_1", []kv{{"a", "2147483649"}, {"b", "0"}}, newer(2147483649, 0))
	genNewest(f, base)
}

// genNewest writes the cases of the newest record of a log: cells in the order of the ring, as hex joined by commas.
func genNewest(f *vecfile, base record) {
	f.note("newest: the valid record of a log that is newer than every other valid record (identical records count as one); seq=N, none when no cell is valid, damaged when no record is newer than all the others.")
	cell := func(seq uint32) []byte { return cellWith(base, seq, 3, nil) }
	erased := make([]byte, cellLen)
	for i := range erased {
		erased[i] = 0xFF
	}
	torn := cell(50)
	torn[20] ^= 1
	add := func(name, want string, cells ...[]byte) {
		hs := make([]string, len(cells))
		for i, c := range cells {
			hs[i] = hexU(c)
		}
		got := newest(cells)
		must(got == want, "%s: the author expects %s, the model gives %s", name, want, got)
		f.add("newest", name, []kv{{"cells", strings.Join(hs, ",")}}, want)
	}
	add("newest_one", "seq=41", cell(41))
	add("newest_two_ordered", "seq=42", cell(41), cell(42))
	add("newest_two_reversed", "seq=42", cell(42), cell(41))
	add("newest_three_scrambled", "seq=102", cell(101), cell(102), cell(100))
	add("newest_wrap", "seq=0", cell(4294967295), cell(0))
	add("newest_wrap_reversed", "seq=0", cell(0), cell(4294967295))
	add("newest_wrap_four", "seq=1", cell(4294967294), cell(4294967295), cell(0), cell(1))
	add("newest_skips_erased_and_torn", "seq=41", erased, torn, cell(41))
	add("newest_all_erased", "none", erased, erased)
	add("newest_all_torn", "none", torn, torn)
	add("newest_identical_twice", "seq=42", cell(42), cell(42))
	add("newest_identical_with_older", "seq=42", cell(41), cell(42), cell(42))
	add("newest_equal_seq_other_bytes", "damaged", cellWith(base, 42, 3, nil), cellWith(base, 42, 4, nil))
	add("newest_equal_seq_beside_older", "damaged", cell(10), cellWith(base, 11, 3, nil), cellWith(base, 11, 4, nil))
	add("newest_2_31_apart", "damaged", cell(5), cell(5+1<<31))
	add("newest_2_31_apart_beside_older", "damaged", cell(4), cell(5), cell(5+1<<31))
	add("newest_cycle_of_three", "damaged", cell(0), cell(0x55555555), cell(0xAAAAAAAA))
	add("newest_unknown_state_counts", "seq=42", cell(41), cellWith(base, 42, 99, nil))
	add("newest_later_layout_counts", "seq=42", cell(41), cellWith(base, 42, 3, func(b []byte) { b[12] = 2 }))
	add("newest_layout_0_skipped", "seq=41", cell(41), cellWith(base, 50, 3, func(b []byte) { b[12] = 0 }))
}
