package main

import (
	"crypto/sha256"
	"encoding/binary"
)

// stage is one (open_at_s, percent_bp) of the policy.
type stage struct {
	openAt uint64
	bp     uint32
}

// rule is a pause or stop rule: (min_sample, max_failure_bp).
type rule struct{ minSample, maxBP uint32 }

// policyIn is every input of the pure policy function (rollout.md section 2).
type policyIn struct {
	devID           string
	groups          []string
	devProduct      [16]byte
	hwRev           int
	running         version
	floor           uint32
	devAudience     [16]byte
	failures        uint32
	lastFailure     uint64
	relID           string
	ver, minCur     version
	secVer, hwMask  uint32
	relProduct      [16]byte
	relAudience     [16]byte
	withdrawn       bool
	salt            string
	test, only, den []string
	stages          []stage
	paused          bool
	maxAttempts     int
	backoff         uint64
	pause, stop     rule
	ended, failed   uint32
	now             uint64
}

// answer is the output of the function (rollout.md section 3). next is 0 except where nextKnown: the rows of section 4
// that give next_eval_s (9, 14 and 16).
type answer struct {
	offer     bool
	reason    string
	bucket    uint32
	next      uint64
	nextKnown bool
	stopMet   bool // suggest_stop: the stop rule is met by the numbers, whichever row decided, and row 1 did not
}

// bucketOf is section 5: the first 8 bytes of SHA-256(salt, a zero byte, device_id), big endian, modulo 10000.
func bucketOf(salt, id string) uint32 {
	h := sha256.Sum256([]byte(salt + "\x00" + id))
	return uint32(binary.BigEndian.Uint64(h[:8]) % 10000)
}

// ruleMet is section 6: ended has reached min_sample and failed times 10000 is above max_failure_bp times ended.
func ruleMet(r rule, ended, failed uint32) bool {
	return ended >= r.minSample && uint64(failed)*10000 > uint64(r.maxBP)*uint64(ended)
}

// inGroup is true when a device group is in the list.
func inGroup(list, groups []string) bool {
	for _, g := range groups {
		for _, l := range list {
			if g == l {
				return true
			}
		}
	}
	return false
}

// invalid is rule 1: a limit of section 2 is broken, in the policy, the release or the device (lengths are in bytes). A policy
// with no stage is valid.
func invalid(p policyIn) bool {
	bad := len(p.stages) > 8 || len(p.salt) > 32 || p.maxAttempts < 1 || p.maxAttempts > 10 || p.backoff > 2592000
	bad = bad || len(p.devID) < 1 || len(p.devID) > 64 || p.hwRev < 0 || p.hwRev > 31 || len(p.relID) < 1 || len(p.relID) > 32
	bad = bad || p.failed > p.ended
	for _, r := range []rule{p.pause, p.stop} {
		bad = bad || r.minSample < 1 || r.maxBP > 10000
	}
	for i, s := range p.stages {
		bad = bad || s.bp > 10000 || (i > 0 && (s.openAt <= p.stages[i-1].openAt || s.bp < p.stages[i-1].bp))
	}
	for _, l := range [][]string{p.test, p.only, p.den, p.groups} {
		bad = bad || len(l) > 8
		for _, n := range l {
			bad = bad || len(n) < 1 || len(n) > 32
		}
	}
	return bad
}

// decide is the policy function: the rules of section 4 in order, the first that matches decides.
func decide(p policyIn) answer {
	salt := p.salt
	if salt == "" {
		salt = p.relID
	}
	bad := invalid(p)
	a := answer{bucket: bucketOf(salt, p.devID), stopMet: !bad && ruleMet(p.stop, p.ended, p.failed)}
	hold := func(r string) answer { a.reason = r; return a }
	switch {
	case bad:
		return hold("HOLD_INVALID_POLICY")
	case p.withdrawn:
		return hold("HOLD_WITHDRAWN")
	case p.devProduct != p.relProduct, p.hwMask>>uint(p.hwRev)&1 == 0,
		p.relAudience != [16]byte{} && p.relAudience != p.devAudience, p.floor > p.secVer:
		return hold("HOLD_NOT_APPLICABLE")
	case !p.running.less(p.ver):
		return hold("HOLD_ALREADY_CURRENT")
	case p.running.less(p.minCur):
		return hold("HOLD_NEEDS_INTERMEDIATE")
	case inGroup(p.den, p.groups):
		return hold("HOLD_DENIED_GROUP")
	case len(p.only) > 0 && !inGroup(p.only, p.groups):
		return hold("HOLD_NOT_IN_AUDIENCE")
	case int(p.failures) >= p.maxAttempts:
		return hold("HOLD_ATTEMPTS_EXHAUSTED")
	case p.failures >= 1 && p.now < p.lastFailure+p.backoff:
		a.next, a.nextKnown = p.lastFailure+p.backoff, true
		return hold("HOLD_BACKOFF")
	case p.paused:
		return hold("HOLD_PAUSED")
	case a.stopMet:
		return hold("HOLD_STOPPED_BY_FAILURE_RATE")
	case ruleMet(p.pause, p.ended, p.failed):
		return hold("HOLD_PAUSED_BY_FAILURE_RATE")
	case inGroup(p.test, p.groups):
		a.offer = true
		return hold("OFFER_TEST_GROUP")
	case len(p.stages) == 0:
		a.nextKnown = true
		return hold("HOLD_NOT_OPEN")
	case p.now < p.stages[0].openAt:
		a.next, a.nextKnown = p.stages[0].openAt, true
		return hold("HOLD_NOT_OPEN")
	}
	last := 0
	for i, s := range p.stages {
		if s.openAt <= p.now {
			last = i
		}
	}
	if p.stages[last].bp > a.bucket {
		a.offer = true
		return hold("OFFER_IN_STAGE")
	}
	a.nextKnown = true
	if last+1 < len(p.stages) {
		a.next = p.stages[last+1].openAt
	}
	return hold("HOLD_NOT_IN_STAGE")
}
