package main

// groupsAndFailures writes rules 6 to 10 of rollout.md section 4, and the salt.
func (g *rgen) groupsAndFailures() {
	p := func(f func(*policyIn)) func(*policyIn) { return f }
	const NG = "OFFER_IN_STAGE"
	g.c("denied_group", "Rule 6: the device is in a deny group.", p(func(x *policyIn) { x.groups = []string{"blocked"}; x.den = []string{"blocked"} }), "HOLD_DENIED_GROUP")
	g.c("denied_one_of_two", "Rule 6: one of the device's two groups is denied.", p(func(x *policyIn) {
		x.groups = []string{"alpha", "blocked"}
		x.den = []string{"zeta", "blocked"}
	}), "HOLD_DENIED_GROUP")
	g.c("denied_not_in_list", "A deny list that holds no group of the device.", p(func(x *policyIn) { x.groups = []string{"alpha"}; x.den = []string{"blocked"} }), NG)
	g.c("denied_before_test_group", "Rules 6 and 13: a denied device that is also in a test group: rule 6 decides.", p(func(x *policyIn) {
		x.groups = []string{"office", "blocked"}
		x.test = []string{"office"}
		x.den = []string{"blocked"}
	}), "HOLD_DENIED_GROUP")
	g.c("only_groups_outside", "Rule 7: only_groups is not empty and the device is in none of them.", p(func(x *policyIn) { x.only = []string{"pilot"} }), "HOLD_NOT_IN_AUDIENCE")
	g.c("only_groups_other_group", "Rule 7: the device is in a group that is not in only_groups.", p(func(x *policyIn) {
		x.only = []string{"pilot"}
		x.groups = []string{"alpha"}
	}), "HOLD_NOT_IN_AUDIENCE")
	g.c("only_groups_inside", "The device is in a group of only_groups.", p(func(x *policyIn) { x.only = []string{"pilot"}; x.groups = []string{"alpha", "pilot"} }), NG)
	g.c("denied_before_only_groups", "Rules 6 and 7: a device that is in only_groups and denied: rule 6 decides.", p(func(x *policyIn) {
		x.only, x.den = []string{"pilot"}, []string{"blocked"}
		x.groups = []string{"pilot", "blocked"}
	}), "HOLD_DENIED_GROUP")
	g.c("only_groups_before_test_group", "Rules 7 and 13: a test-group device outside only_groups: rule 7 decides.", p(func(x *policyIn) {
		x.only, x.test = []string{"pilot"}, []string{"office"}
		x.groups = []string{"office"}
	}), "HOLD_NOT_IN_AUDIENCE")
	g.c("attempts_exhausted", "Rule 8: three failures, max_attempts 3.", p(func(x *policyIn) { x.failures = 3 }), "HOLD_ATTEMPTS_EXHAUSTED")
	g.c("attempts_exhausted_more", "Rule 8: four failures.", p(func(x *policyIn) { x.failures = 4 }), "HOLD_ATTEMPTS_EXHAUSTED")
	g.c("attempts_left", "Two failures, max_attempts 3, the last long ago.", p(func(x *policyIn) { x.failures, x.lastFailure, x.backoff = 2, 100, 3600 }), NG)
	g.c("attempts_exhausted_before_backoff", "Rules 8 and 9: exhausted and inside the wait: rule 8 decides.", p(func(x *policyIn) {
		x.failures, x.lastFailure, x.backoff = 3, x.now-10, 3600
	}), "HOLD_ATTEMPTS_EXHAUSTED")
	g.c("backoff", "Rule 9: one failure 100 s ago, a wait of 3600 s: next_eval_s is the end of the wait.", p(func(x *policyIn) {
		x.failures, x.lastFailure, x.backoff = 1, x.now-100, 3600
	}), "HOLD_BACKOFF", 1003500)
	g.c("backoff_last_second", "Rule 9: one second before the end of the wait.", p(func(x *policyIn) {
		x.failures, x.lastFailure, x.backoff = 1, x.now-3599, 3600
	}), "HOLD_BACKOFF", 1000001)
	g.c("backoff_ended", "The wait ends exactly now (now is not before the end).", p(func(x *policyIn) {
		x.failures, x.lastFailure, x.backoff = 1, x.now-3600, 3600
	}), NG)
	g.c("backoff_zero", "retry_backoff_s 0: no wait.", p(func(x *policyIn) {
		x.failures, x.lastFailure, x.backoff = 1, x.now-1, 0
	}), NG)
	g.c("backoff_before_paused", "Rules 9 and 10: inside the wait and paused: rule 9 decides.", p(func(x *policyIn) {
		x.failures, x.lastFailure, x.backoff, x.paused = 1, x.now-100, 3600, true
	}), "HOLD_BACKOFF", 1003500)
	g.c("paused", "Rule 10: the operator's pause.", p(func(x *policyIn) { x.paused = true }), "HOLD_PAUSED")
	g.c("paused_before_test_group", "Rules 10 and 13: paused, and the device is in a test group: rule 10 decides.", p(func(x *policyIn) {
		x.paused, x.test, x.groups = true, []string{"office"}, []string{"office"}
	}), "HOLD_PAUSED")
	g.c("salt_default_is_release", "An empty salt is the release_id: the bucket equals that of the explicit salt rel-1 (the next case).", nil, NG)
	g.c("salt_explicit_same", "The salt rel-1 given explicitly: the same bucket.", p(func(x *policyIn) { x.salt = "rel-1" }), NG)
	g.c("salt_fixed_other_release", "A fixed salt and another release id: the bucket of the salt, not of the release.", p(func(x *policyIn) {
		x.salt, x.relID = "fixed-1", "rel-2"
	}), NG)
	g.c("salt_other_release", "The default salt of another release, rel-2: another bucket for the same device.", p(func(x *policyIn) { x.relID = "rel-2" }), NG)
}
