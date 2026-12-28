package main

import (
	"crypto/ed25519"
	"strings"
)

// device is what a device knows when it is offered a manifest: the facts of manifest.md section 3.
type device struct {
	product, audience [16]byte
	hwRev             int
	slotCap, floor    uint32
	running           version
	last              *[32]byte // the digest of the last confirmed attempt; nil for none
	algs              string    // the signature algorithms of its crypto, joined by commas
	trial             bool      // the platform can boot a slot once on trial
	attempt           string    // none, or active
	confirmed         bool      // the running image is confirmed
	failures          int       // failed attempts since the last restart
	precheck          string    // OK, BUSY or BATTERY_LOW
}

// kvs lists every fact of the device in the order of the vector files.
func (d device) kvs() []kv {
	last := "-"
	if d.last != nil {
		last = hexU(d.last[:])
	}
	return []kv{{"product", hexU(d.product[:])}, {"hw_rev", num(d.hwRev)}, {"audience", hexU(d.audience[:])},
		{"slot_capacity", num(d.slotCap)}, {"running", d.running.String()}, {"floor", num(d.floor)},
		{"last_digest", last}, {"algs", d.algs}, {"trial", flag01(d.trial)}, {"attempt", d.attempt},
		{"confirmed", flag01(d.confirmed)}, {"failures", num(d.failures)}, {"precheck", d.precheck}}
}

// diff lists the facts of d that differ from those of base.
func (d device) diff(base device) (out []kv) {
	a, b := d.kvs(), base.kvs()
	for i := range a {
		if a[i] != b[i] {
			out = append(out, a[i])
		}
	}
	return out
}

// lastDigest is the digest of the last confirmed attempt. The document does not say what an equal version means when there is
// none, so no vector has that case.
func (d device) lastDigest() [32]byte {
	must(d.last != nil, "no vector has an equal version and no last confirmed digest")
	return *d.last
}

// parseBody reads a body by the table of fields. It is false when the length is not 108, or the magic, the layout, a flag or
// the size is wrong: the checks of step 2.
func parseBody(b []byte) (m manifest, ok bool) {
	if len(b) != bodyLen {
		return m, false
	}
	m = manifest{magic: string(b[0:8]), layout: b[8], digestAlg: b[9], sigAlg: b[10], tgt: b[11],
		imageSize: le.Uint32(b[12:]), ver: decVersion(b[48:]), minCur: decVersion(b[56:]),
		secVer: le.Uint32(b[64:]), hwMask: le.Uint32(b[68:]), flags: le.Uint32(b[104:])}
	copy(m.digest[:], b[16:48])
	copy(m.product[:], b[72:88])
	copy(m.audience[:], b[88:104])
	return m, m.magic == "TPPUMNF1" && m.layout == 1 && m.flags == 0 && m.imageSize != 0
}

// check is the order of manifest.md section 3: the first step that fails gives its reason; the answer is ACCEPTED when none does.
// Within a step it tests in the order of the listing of that step; no vector depends on that order.
func (d device) check(body, sig []byte, keyID uint32, keys map[uint32]ed25519.PublicKey) string {
	switch { // step 1
	case d.attempt != "none":
		return "ATTEMPT_ACTIVE"
	case !d.confirmed:
		return "TRIAL_PENDING"
	case d.failures >= 5:
		return "TOO_MANY_FAILURES"
	case d.precheck != "OK":
		return d.precheck
	}
	m, ok := parseBody(body) // step 2
	if !ok {
		return "BAD_MANIFEST"
	}
	must(m.digestAlg == 1, "no vector has a digest_alg other than 1 (the document does not say which step refuses it)")
	switch { // step 3
	case !strings.Contains(","+d.algs+",", ","+num(m.sigAlg)+","):
		return "UNSUPPORTED_ALG"
	case m.tgt != 0:
		return "UNSUPPORTED_TARGET"
	case !d.trial:
		return "UNSUPPORTED_PLATFORM"
	}
	switch { // step 4
	case m.product != d.product:
		return "WRONG_PRODUCT"
	case d.hwRev > 31 || m.hwMask>>uint(d.hwRev)&1 == 0:
		return "WRONG_HARDWARE"
	case m.audience != [16]byte{} && m.audience != d.audience:
		return "WRONG_AUDIENCE"
	}
	if m.imageSize > d.slotCap { // step 5
		return "TOO_LARGE"
	}
	pub, known := keys[keyID] // step 6
	switch {
	case !known:
		return "UNKNOWN_KEY"
	case !ed25519.Verify(pub, body, sig):
		return "BAD_SIGNATURE"
	}
	switch { // step 7
	case m.ver.less(d.running):
		return "DOWNGRADE"
	case m.ver == d.running && m.digest == d.lastDigest():
		return "SAME_IMAGE"
	case m.secVer < d.floor:
		return "SECURITY_VERSION_LOW"
	case d.running.less(m.minCur):
		return "MIN_VERSION"
	}
	return "ACCEPTED"
}
