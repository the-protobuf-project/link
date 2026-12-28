package main

import (
	"fmt"
	"strings"
)

// rgen holds what the rollout cases are built from.
type rgen struct {
	f    *vecfile
	base policyIn
}

// list is a list of names as one word: joined by commas, or - for none.
func list(a []string) string {
	if len(a) == 0 {
		return "-"
	}
	return strings.Join(a, ",")
}

// word is a text as one word: - for the empty text.
func word(s string) string {
	if s == "" {
		return "-"
	}
	return s
}

// kvs lists every input of the function in the order of the vector files.
func (p policyIn) kvs() []kv {
	st := make([]string, len(p.stages))
	for i, s := range p.stages {
		st[i] = fmt.Sprintf("%d:%d", s.openAt, s.bp)
	}
	return []kv{{"dev_id", word(p.devID)}, {"dev_groups", list(p.groups)}, {"dev_product", hexU(p.devProduct[:])}, {"dev_hw_rev", num(p.hwRev)},
		{"dev_running", p.running.String()}, {"dev_floor", num(p.floor)}, {"dev_audience", hexU(p.devAudience[:])},
		{"dev_failures", num(p.failures)}, {"dev_last_failure_s", num(p.lastFailure)},
		{"rel_id", word(p.relID)}, {"rel_version", p.ver.String()}, {"rel_security_version", num(p.secVer)}, {"rel_min_current", p.minCur.String()},
		{"rel_hw_mask", num(p.hwMask)}, {"rel_product", hexU(p.relProduct[:])}, {"rel_audience", hexU(p.relAudience[:])},
		{"rel_withdrawn", flag01(p.withdrawn)}, {"pol_salt", word(p.salt)}, {"pol_test_groups", list(p.test)},
		{"pol_only_groups", list(p.only)}, {"pol_deny_groups", list(p.den)}, {"pol_stages", word(strings.Join(st, ","))},
		{"pol_paused", flag01(p.paused)}, {"pol_max_attempts", num(p.maxAttempts)}, {"pol_retry_backoff_s", num(p.backoff)},
		{"pol_pause_rule", fmt.Sprintf("%d:%d", p.pause.minSample, p.pause.maxBP)},
		{"pol_stop_rule", fmt.Sprintf("%d:%d", p.stop.minSample, p.stop.maxBP)},
		{"fleet_ended", num(p.ended)}, {"fleet_failed", num(p.failed)}, {"now_s", num(p.now)}}
}

// genRollout writes rollout.vec.
func genRollout() *vecfile {
	prod := pad16("tpp-updates-test")
	g := &rgen{f: newFile("rollout.vec", "rollout")}
	g.base = policyIn{devID: "dev-0001", devProduct: prod, hwRev: 3, running: version{1, 2, 3, 4}, floor: 5,
		relID: "rel-1", ver: version{1, 3, 0, 0}, minCur: version{1, 2, 0, 0}, secVer: 6, hwMask: 0x0A, relProduct: prod,
		stages:      []stage{{0, 0}, {86400, 100}, {259200, 1000}, {604800, 10000}},
		maxAttempts: 3, backoff: 0, pause: rule{20, 500}, stop: rule{20, 2000}, now: 1000000}
	g.header()
	g.buckets()
	g.f.note("")
	g.f.note("The function: the rules of rollout.md section 4, in order. The first lines are the base that the cases change.")
	g.f.raw("base", g.base.kvs())
	g.f.note("")
	g.invalidAndFacts()
	g.groupsAndFailures()
	g.stagesAndEdges()
	g.pauseAndStop()
	g.deviceLimits()
	g.failuresAndNext()
	return g.f
}

// header writes the first comments.
func (g *rgen) header() {
	g.f.note("rollout.vec: the bucket and the decision of the policy function (docs/updates/rollout.md sections 3 to 6).")
	g.f.note("bucket: the first 8 bytes of SHA-256(salt, a zero byte, device_id) as a big-endian u64, modulo 10000. Strings are hex here.")
}

// buckets writes the bucket cases: the five worked values of rollout.md section 5 first.
func (g *rgen) buckets() {
	n := 0
	add := func(note, salt, id string) {
		h := bucketOf(salt, id)
		sum := sum256(salt + "\x00" + id)
		n++
		g.f.note(fmt.Sprintf("salt %+q, device_id %+q%s", salt, id, note))
		g.f.add("bucket", fmt.Sprintf("bucket_%02d", n), []kv{{"salt", hexU([]byte(salt))}, {"device", hexU([]byte(id))}},
			fmt.Sprintf("hash8=%s bucket=%d", hexU(sum[:8]), h))
	}
	for _, w := range [][2]string{{"rel-1", "dev-0001"}, {"rel-1", "dev-0002"}, {"rel-2", "dev-0001"}, {"", "a"}, {"fw-2.0.0", "board-7f3a"}} {
		add(" (worked value of rollout.md section 5)", w[0], w[1])
	}
	for _, s := range []string{"rel-1", "rel-2", "rel-3", "rel-4", "rel-10", "fw-2.0.0", "", "0123456789abcdef0123456789abcdef"} {
		for _, d := range []string{"dev-0003", "dev-0100", "x", "board-7f3a", "dev-99999", "Gerät-1"} {
			if (s == "rel-1" || s == "rel-2" || s == "fw-2.0.0") && (d == "dev-0001" || d == "dev-0002" || d == "board-7f3a" || d == "a") {
				continue
			}
			add("", s, d)
		}
	}
	add(" (a device_id of 64 bytes)", "rel-1", strings.Repeat("d", 64))
	add(" (a salt of 32 bytes and a device_id of one byte)", strings.Repeat("s", 32), "z")
}
