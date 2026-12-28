package main

import (
	"fmt"
	"strings"
)

// diff lists the inputs of p that differ from those of base.
func (p policyIn) diff(base policyIn) (out []kv) {
	a, b := p.kvs(), base.kvs()
	for i := range a {
		if a[i] != b[i] {
			out = append(out, a[i])
		}
	}
	return out
}

// c writes one decision case: mod changes the base, reason is the answer the author expects (the function of rollout_model.go
// must give the same), and next is given exactly when the row of rollout.md section 4 gives next_eval_s (every other row
// has next_eval_s 0, which is written too). suggest_stop is written in every case: 1 when the stop rule is met by the
// numbers whichever row decided, else 0.
func (g *rgen) c(name, ref string, mod func(*policyIn), reason string, next ...uint64) {
	p := g.base
	if mod != nil {
		mod(&p)
	}
	a := decide(p)
	must(a.reason == reason, "%s: the author expects %s, the function gives %s", name, reason, a.reason)
	res := fmt.Sprintf("offer=%s reason=%s bucket=%d", flag01(a.offer), a.reason, a.bucket)
	if a.nextKnown {
		must(len(next) == 1 && next[0] == a.next, "%s: next_eval_s expected %v, the function gives %d", name, next, a.next)
	} else {
		must(len(next) == 0 && a.next == 0, "%s: next_eval_s is 0 in this row", name)
	}
	res += " next=" + num(a.next) + " stop=" + flag01(a.stopMet)
	must(a.reason != "HOLD_STOPPED_BY_FAILURE_RATE" || a.stopMet, "%s: the stop row without the stop rule met", name)
	g.f.note(ref)
	g.f.add("decide", name, p.diff(g.base), res)
}

// stg makes stages from pairs of open_at_s and percent_bp.
func stg(v ...uint64) (out []stage) {
	for i := 0; i < len(v); i += 2 {
		out = append(out, stage{v[i], uint32(v[i+1])})
	}
	return out
}

// names makes n group names g1 to gn.
func names(n int) (out []string) {
	for i := 1; i <= n; i++ {
		out = append(out, fmt.Sprintf("g%d", i))
	}
	return out
}

// invalidAndFacts writes rules 1 to 5 of rollout.md section 4.
func (g *rgen) invalidAndFacts() {
	const IN, WD, NA = "HOLD_INVALID_POLICY", "HOLD_WITHDRAWN", "HOLD_NOT_APPLICABLE"
	p := func(f func(*policyIn)) func(*policyIn) { return f }
	g.c("base_offered", "The base: the four stages are open, the last has 10000, the bucket is 2087 (rule 15).", nil, "OFFER_IN_STAGE")
	g.c("invalid_stage_times_equal", "Rule 1: two stages at the same time (open_at_s must rise strictly).", p(func(x *policyIn) { x.stages = stg(0, 0, 0, 100) }), IN)
	g.c("invalid_stage_times_falling", "Rule 1: the second stage opens before the first.", p(func(x *policyIn) { x.stages = stg(100, 0, 50, 100) }), IN)
	g.c("invalid_percent_falling", "Rule 1: percent_bp falls from 500 to 100.", p(func(x *policyIn) { x.stages = stg(0, 500, 100, 100) }), IN)
	g.c("invalid_percent_10001", "Rule 1: percent_bp 10001.", p(func(x *policyIn) { x.stages = stg(0, 10001) }), IN)
	g.c("invalid_nine_stages", "Rule 1: nine stages (up to 8).", p(func(x *policyIn) { x.stages = stg(1, 0, 2, 1, 3, 2, 4, 3, 5, 4, 6, 5, 7, 6, 8, 7, 9, 8) }), IN)
	g.c("invalid_max_attempts_0", "Rule 1: max_attempts 0 (1 to 10).", p(func(x *policyIn) { x.maxAttempts = 0 }), IN)
	g.c("invalid_max_attempts_11", "Rule 1: max_attempts 11.", p(func(x *policyIn) { x.maxAttempts = 11 }), IN)
	g.c("invalid_backoff_2592001", "Rule 1: retry_backoff_s 2592001 (up to 2592000).", p(func(x *policyIn) { x.backoff = 2592001 }), IN)
	g.c("invalid_nine_test_groups", "Rule 1: nine test groups (up to 8).", p(func(x *policyIn) { x.test = names(9) }), IN)
	g.c("invalid_group_name_33", "Rule 1: a group name of 33 bytes (1 to 32).", p(func(x *policyIn) { x.only = []string{strings.Repeat("n", 33)} }), IN)
	g.c("invalid_salt_33", "Rule 1: a salt of 33 bytes (0 to 32).", p(func(x *policyIn) { x.salt = strings.Repeat("s", 33) }), IN)
	g.c("invalid_before_withdrawn", "Rules 1 and 2: an invalid policy on a withdrawn release: rule 1 decides.", p(func(x *policyIn) { x.stages = stg(0, 10001); x.withdrawn = true }), IN)
	g.c("limit_eight_stages", "The limit: eight stages are valid.", p(func(x *policyIn) { x.stages = stg(1, 0, 2, 1, 3, 2, 4, 3, 5, 4, 6, 5, 7, 6, 8, 10000) }), "OFFER_IN_STAGE")
	g.c("limit_max_attempts_1", "The limit: max_attempts 1 and no failure.", p(func(x *policyIn) { x.maxAttempts = 1 }), "OFFER_IN_STAGE")
	g.c("limit_max_attempts_10", "The limit: max_attempts 10.", p(func(x *policyIn) { x.maxAttempts = 10 }), "OFFER_IN_STAGE")
	g.c("limit_backoff_2592000", "The limit: retry_backoff_s 2592000.", p(func(x *policyIn) { x.backoff, x.now = 2592000, 3000000 }), "OFFER_IN_STAGE")
	g.c("limit_salt_32", "The limit: a salt of 32 bytes.", p(func(x *policyIn) { x.salt = strings.Repeat("s", 32) }), "OFFER_IN_STAGE")
	g.c("limit_eight_groups", "The limit: eight test groups, the device in none.", p(func(x *policyIn) { x.test = names(8) }), "OFFER_IN_STAGE")
	g.c("limit_group_name_32", "The limit: a test group of 32 bytes, the device in it.", p(func(x *policyIn) {
		x.test = []string{strings.Repeat("n", 32)}
		x.groups = x.test
	}), "OFFER_TEST_GROUP")
	g.c("withdrawn", "Rule 2: the release is withdrawn.", p(func(x *policyIn) { x.withdrawn = true }), WD)
	g.c("withdrawn_before_not_applicable", "Rules 2 and 3: withdrawn and a wrong product: rule 2 decides.", p(func(x *policyIn) { x.withdrawn = true; x.devProduct[0] ^= 1 }), WD)
	g.c("not_applicable_product", "Rule 3: the product_id differs.", p(func(x *policyIn) { x.devProduct[0] ^= 1 }), NA)
	g.c("not_applicable_hardware", "Rule 3: bit 2 of hw_mask (0x0A) is clear, this board is revision 2.", p(func(x *policyIn) { x.hwRev = 2 }), NA)
	g.c("not_applicable_audience", "Rule 3: the release has an audience and the device has none.", p(func(x *policyIn) { x.relAudience = pad16("group-a") }), NA)
	g.c("not_applicable_other_audience", "Rule 3: the release has an audience that is not the device's.", p(func(x *policyIn) {
		x.relAudience, x.devAudience = pad16("group-a"), pad16("group-b")
	}), NA)
	g.c("not_applicable_floor", "Rule 3: the device's security_floor 7 is above the release's security_version 6.", p(func(x *policyIn) { x.floor = 7 }), NA)
	g.c("applicable_floor_equal", "The floor equal to the release's security_version is not above it.", p(func(x *policyIn) { x.floor = 6 }), "OFFER_IN_STAGE")
	g.c("applicable_audience_match", "The audiences are equal.", p(func(x *policyIn) {
		x.relAudience, x.devAudience = pad16("group-a"), pad16("group-a")
	}), "OFFER_IN_STAGE")
	g.c("applicable_release_for_all", "The release has no audience and the device has one.", p(func(x *policyIn) { x.devAudience = pad16("group-a") }), "OFFER_IN_STAGE")
	g.c("not_applicable_before_current", "Rules 3 and 4: a wrong product on a running version equal to the release's: rule 3 decides.", p(func(x *policyIn) {
		x.devProduct[0] ^= 1
		x.running = x.ver
	}), NA)
	g.c("already_current_equal", "Rule 4: the running version equals the release's.", p(func(x *policyIn) { x.running = x.ver }), "HOLD_ALREADY_CURRENT")
	g.c("already_current_newer", "Rule 4: the running version is above the release's.", p(func(x *policyIn) { x.running = version{2, 0, 0, 0} }), "HOLD_ALREADY_CURRENT")
	g.c("already_current_before_intermediate", "Rules 4 and 5: current and below a minimum that is above the release: rule 4 decides.", p(func(x *policyIn) {
		x.running = x.ver
		x.minCur = version{1, 4, 0, 0}
	}), "HOLD_ALREADY_CURRENT")
	g.c("needs_intermediate", "Rule 5: the running version 1.2.3.4 is below min_current_version 1.2.3.5.", p(func(x *policyIn) { x.minCur = version{1, 2, 3, 5} }), "HOLD_NEEDS_INTERMEDIATE")
	g.c("minimum_is_running", "min_current_version equal to the running version is not above it.", p(func(x *policyIn) { x.minCur = version{1, 2, 3, 4} }), "OFFER_IN_STAGE")
	g.c("minimum_zero", "min_current_version all zero: no minimum.", p(func(x *policyIn) { x.minCur = version{} }), "OFFER_IN_STAGE")
}
