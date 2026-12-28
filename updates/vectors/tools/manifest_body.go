package main

import (
	"crypto/sha256"
	"encoding/binary"
	"fmt"
)

// bodyLen is the length of the manifest body (manifest.md section 1).
const bodyLen = 108

var le = binary.LittleEndian

// version is the four numbers of manifest.md section 1: major u8, minor u8, revision u16, build u32.
type version struct {
	major, minor uint8
	rev          uint16
	build        uint32
}

// enc writes the version as 8 bytes: the fields in that order, little endian.
func (v version) enc() []byte {
	b := []byte{v.major, v.minor, 0, 0, 0, 0, 0, 0}
	le.PutUint16(b[2:], v.rev)
	le.PutUint32(b[4:], v.build)
	return b
}

// decVersion reads 8 bytes as enc writes them.
func decVersion(b []byte) version {
	return version{b[0], b[1], le.Uint16(b[2:]), le.Uint32(b[4:])}
}

// String is the text form of the vector files, major.minor.revision.build.
func (v version) String() string { return fmt.Sprintf("%d.%d.%d.%d", v.major, v.minor, v.rev, v.build) }

// less orders versions by major, then minor, then revision, then build (manifest.md section 4).
func (v version) less(w version) bool {
	a := [4]uint64{uint64(v.major), uint64(v.minor), uint64(v.rev), uint64(v.build)}
	b := [4]uint64{uint64(w.major), uint64(w.minor), uint64(w.rev), uint64(w.build)}
	for i := range a {
		if a[i] != b[i] {
			return a[i] < b[i]
		}
	}
	return false
}

// manifest holds the fields of the body, in the order of manifest.md section 1.
type manifest struct {
	magic                          string
	layout, digestAlg, sigAlg, tgt uint8
	imageSize                      uint32
	digest                         [32]byte
	ver, minCur                    version
	secVer, hwMask                 uint32
	product, audience              [16]byte
	flags                          uint32
}

// field is one row of the table of manifest.md section 1.
type field struct {
	name      string
	off, size int
}

// fields is the table of manifest.md section 1: the offset and size of every field.
var fields = []field{
	{"magic", 0, 8}, {"layout", 8, 1}, {"digest_alg", 9, 1}, {"sig_alg", 10, 1}, {"target", 11, 1},
	{"image_size", 12, 4}, {"image_digest", 16, 32}, {"version", 48, 8}, {"min_current_version", 56, 8},
	{"security_version", 64, 4}, {"hw_mask", 68, 4}, {"product_id", 72, 16}, {"audience", 88, 16}, {"flags", 104, 4},
}

// encode writes the 108 bytes of the body.
func (m manifest) encode() []byte {
	b := make([]byte, bodyLen)
	copy(b[0:], m.magic)
	b[8], b[9], b[10], b[11] = m.layout, m.digestAlg, m.sigAlg, m.tgt
	le.PutUint32(b[12:], m.imageSize)
	copy(b[16:], m.digest[:])
	copy(b[48:], m.ver.enc())
	copy(b[56:], m.minCur.enc())
	le.PutUint32(b[64:], m.secVer)
	le.PutUint32(b[68:], m.hwMask)
	copy(b[72:], m.product[:])
	copy(b[88:], m.audience[:])
	le.PutUint32(b[104:], m.flags)
	return b
}

// sum256 is the SHA-256 of a text, for the fixed digests of the vectors.
func sum256(s string) (d [32]byte) { return sha256.Sum256([]byte(s)) }

// pad16 is a text of at most 16 bytes as a 16-byte array, padded with zeros.
func pad16(s string) (a [16]byte) {
	must(len(s) <= 16, "text too long: %s", s)
	copy(a[:], s)
	return
}
