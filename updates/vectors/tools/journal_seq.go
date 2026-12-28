package main

import (
	"bytes"
	"strconv"
)

// newest is the newest record of a log of cells (journal.md section 2): the valid record that is newer than every other valid
// record; two valid records of identical bytes count as one. The answer is seq=N, none (no valid record), or damaged (there is no
// such record: equal seq and other bytes, a difference of exactly 2^31, or a cycle).
func newest(cells [][]byte) string {
	var valid [][]byte
	for _, c := range cells {
		if w, _ := read(c); w != "valid" {
			continue
		}
		dup := false
		for _, v := range valid {
			dup = dup || bytes.Equal(v, c)
		}
		if !dup {
			valid = append(valid, c)
		}
	}
	if len(valid) == 0 {
		return "none"
	}
	for i, a := range valid {
		top := true
		for j, b := range valid {
			top = top && (i == j || newer(le.Uint32(a[4:]), le.Uint32(b[4:])) == "A")
		}
		if top {
			return "seq=" + strconv.FormatUint(uint64(le.Uint32(a[4:])), 10)
		}
	}
	return "damaged"
}

// effective is the state and reason that the core works with for a valid cell: a state outside 2 to 10 is FAILED (10) with
// reason STORE_ERROR (25), the other numbers as they are (journal.md section 2, Evolution).
func effective(cell []byte) string {
	st, rs := cell[13], cell[14]
	if st < 2 || st > 10 {
		st, rs = 10, 25
	}
	return "state=" + num(st) + " reason=" + num(rs)
}
