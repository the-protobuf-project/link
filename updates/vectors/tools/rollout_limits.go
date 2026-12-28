package main

import "strings"

// rep is the text s repeated n times.
func rep(s string, n int) string { return strings.Repeat(s, n) }

// deviceLimits writes rule 1 for the inputs of the device and the release (rollout.md section 2: every limit is tested, whoever
// supplies the input), the limits of the pause and stop rules, and the policy with no stage.
func (g *rgen) deviceLimits() {
	p := func(f func(*policyIn)) func(*policyIn) { return f }
	const IN, OF = "HOLD_INVALID_POLICY", "OFFER_IN_STAGE"
	g.c("invalid_device_id_empty", "Rule 1: a device_id of 0 bytes (1 to 64); the file writes it as -.", p(func(x *policyIn) { x.devID = "" }), IN)
	g.c("invalid_device_id_65", "Rule 1: a device_id of 65 bytes.", p(func(x *policyIn) { x.devID = rep("d", 65) }), IN)
	g.c("limit_device_id_64", "The limit: a device_id of 64 bytes.", p(func(x *policyIn) { x.devID = rep("d", 64) }), OF)
	g.c("limit_device_id_1", "The limit: a device_id of 1 byte.", p(func(x *policyIn) { x.devID = "x" }), OF)
	g.c("invalid_hw_rev_32", "Rule 1: hw_rev 32 (0 to 31); a shift by 32 is not the same in every language.", p(func(x *policyIn) { x.hwRev = 32 }), IN)
	g.c("invalid_hw_rev_255", "Rule 1: hw_rev 255.", p(func(x *policyIn) { x.hwRev = 255 }), IN)
	g.c("limit_hw_rev_31", "The limit: hw_rev 31 with bit 31 of hw_mask set.", p(func(x *policyIn) { x.hwRev, x.hwMask = 31, 0x80000000 }), OF)
	g.c("limit_hw_rev_0", "The limit: hw_rev 0 with bit 0 of hw_mask set.", p(func(x *policyIn) { x.hwRev, x.hwMask = 0, 1 }), OF)
	g.c("invalid_nine_device_groups", "Rule 1: the device has nine groups (up to 8).", p(func(x *policyIn) { x.groups = names(9) }), IN)
	g.c("limit_eight_device_groups", "The limit: the device has eight groups.", p(func(x *policyIn) { x.groups = names(8) }), OF)
	g.c("invalid_device_group_name_33", "Rule 1: a group of the device has a name of 33 bytes.", p(func(x *policyIn) { x.groups = []string{rep("n", 33)} }), IN)
	g.c("limit_device_group_name_32", "The limit: a group of the device has a name of 32 bytes.", p(func(x *policyIn) { x.groups = []string{rep("n", 32)} }), OF)
	g.c("invalid_device_group_name_empty", "Rule 1: a group of the device has a name of 0 bytes (a list is split at every comma: a, followed by a comma and nothing).", p(func(x *policyIn) { x.groups = []string{"a", ""} }), IN)
	g.c("invalid_group_name_empty", "Rule 1: a group name of 0 bytes in deny_groups.", p(func(x *policyIn) { x.den = []string{"", "b"} }), IN)
	g.c("invalid_release_id_empty", "Rule 1: a release_id of 0 bytes (1 to 32); the salt is empty too, so it would be the empty release_id.", p(func(x *policyIn) { x.relID = "" }), IN)
	g.c("invalid_release_id_33", "Rule 1: a release_id of 33 bytes.", p(func(x *policyIn) { x.relID = rep("r", 33) }), IN)
	g.c("limit_release_id_32", "The limit: a release_id of 32 bytes.", p(func(x *policyIn) { x.relID = rep("r", 32) }), OF)
	g.c("invalid_release_id_empty_with_salt", "Rule 1: a release_id of 0 bytes is invalid also when a salt is given.", p(func(x *policyIn) { x.relID, x.salt = "", "fixed-1" }), IN)
	g.c("invalid_pause_min_sample_0", "Rule 1: the pause rule has min_sample 0 (1 and up).", p(func(x *policyIn) { x.pause = rule{0, 500} }), IN)
	g.c("invalid_stop_min_sample_0", "Rule 1: the stop rule has min_sample 0.", p(func(x *policyIn) { x.stop = rule{0, 2000} }), IN)
	g.c("invalid_pause_bp_10001", "Rule 1: the pause rule has max_failure_bp 10001 (0 to 10000).", p(func(x *policyIn) { x.pause = rule{20, 10001} }), IN)
	g.c("invalid_stop_bp_10001", "Rule 1: the stop rule has max_failure_bp 10001.", p(func(x *policyIn) { x.stop = rule{20, 10001} }), IN)
	g.c("limit_min_sample_1", "The limit: min_sample 1; one ended attempt that failed is above 500 basis points (the stop rule, 2000, is met too).", p(func(x *policyIn) {
		x.pause, x.stop, x.ended, x.failed = rule{1, 500}, rule{1, 2000}, 1, 1
	}), "HOLD_STOPPED_BY_FAILURE_RATE")
	g.c("limit_max_failure_bp_10000", "The limit: max_failure_bp 10000 is never met, also when every attempt failed.", p(func(x *policyIn) {
		x.pause, x.stop, x.ended, x.failed = rule{20, 10000}, rule{20, 10000}, 1000, 1000
	}), OF)
	g.c("limit_max_failure_bp_0", "The limit: max_failure_bp 0 is met by one failure in a sample.", p(func(x *policyIn) {
		x.pause, x.stop, x.ended, x.failed = rule{20, 0}, rule{20, 10000}, 20, 1
	}), "HOLD_PAUSED_BY_FAILURE_RATE")
	g.c("invalid_failed_above_ended", "Rule 1: fleet.failed 21 above fleet.ended 20.", p(func(x *policyIn) { x.ended, x.failed = 20, 21 }), IN)
	g.c("limit_failed_equals_ended", "The limit: fleet.failed equal to fleet.ended is valid (the stop rule is met).", p(func(x *policyIn) { x.ended, x.failed = 20, 20 }), "HOLD_STOPPED_BY_FAILURE_RATE")
	g.c("invalid_with_stop_met_numbers", "Rule 1: a broken limit and numbers that would meet the stop rule: suggest_stop is 0, the numbers are not trusted.", p(func(x *policyIn) {
		x.ended, x.failed, x.maxAttempts = 20, 5, 0
	}), IN)
	g.c("no_stage_not_open", "A policy with no stage is valid: no stage is open, next_eval_s is 0 (nothing to wait for).", p(func(x *policyIn) { x.stages = nil }), "HOLD_NOT_OPEN", 0)
	g.c("no_stage_test_group", "No stage and the device is in a test group: offered, as before any stage.", p(func(x *policyIn) {
		x.stages, x.test, x.groups = nil, []string{"office"}, []string{"office"}
	}), "OFFER_TEST_GROUP")
	g.c("no_stage_withdrawn", "No stage and a withdrawn release: the earlier row decides.", p(func(x *policyIn) { x.stages, x.withdrawn = nil, true }), "HOLD_WITHDRAWN")
	g.c("no_stage_paused", "No stage and a pause: row 10 comes before row 14.", p(func(x *policyIn) { x.stages, x.paused = nil, true }), "HOLD_PAUSED")
}

// failuresAndNext writes the cases of row 9 with no failure, suggest_stop under every earlier row, and the rows whose
// next_eval_s is 0 although a stage or a wait lies ahead.
func (g *rgen) failuresAndNext() {
	p := func(f func(*policyIn)) func(*policyIn) { return f }
	const OF = "OFFER_IN_STAGE"
	one := stg(0, 10000)
	g.c("backoff_no_failure_ignored", "Row 9: failures 0, so last_failure_s is not read: 100 s is before 0 plus 3600, and still no wait.", p(func(x *policyIn) {
		x.stages, x.now, x.failures, x.lastFailure, x.backoff = one, 100, 0, 0, 3600
	}), OF)
	g.c("backoff_no_failure_recent_time", "Row 9: failures 0 and a last_failure_s that is 10 s ago: ignored.", p(func(x *policyIn) {
		x.failures, x.lastFailure, x.backoff = 0, x.now-10, 3600
	}), OF)
	g.c("backoff_one_failure_from_zero", "Row 9: failures 1 and last_failure_s 0: the wait applies, next_eval_s is 3600.", p(func(x *policyIn) {
		x.stages, x.now, x.failures, x.lastFailure, x.backoff = one, 100, 1, 0, 3600
	}), "HOLD_BACKOFF", 3600)
	g.c("next_zero_paused", "next_eval_s is 0 in a row that is not 9, 14 or 16: paused at day 0, stage 1 opens at 86400, and the answer does not change by itself.", p(func(x *policyIn) {
		x.now, x.paused = 0, true
	}), "HOLD_PAUSED")
	g.c("next_zero_attempts_exhausted", "next_eval_s 0 in row 8: the wait of the last failure is not looked at.", p(func(x *policyIn) {
		x.failures, x.lastFailure, x.backoff = 3, x.now-10, 3600
	}), "HOLD_ATTEMPTS_EXHAUSTED")
	g.c("next_zero_offer_in_stage_later_stage", "next_eval_s 0 in row 15: a later stage opens, but a larger percentage only adds devices.", p(func(x *policyIn) {
		x.now, x.devID = 86400, probe(50)
	}), OF)
	g.c("next_zero_withdrawn", "next_eval_s 0 in row 2, with a stage still to open.", p(func(x *policyIn) { x.now, x.withdrawn = 0, true }), "HOLD_WITHDRAWN")
	met := func(f func(*policyIn)) func(*policyIn) {
		return func(x *policyIn) { x.ended, x.failed = 20, 5; f(x) }
	}
	g.c("stop_flag_under_withdrawn", "suggest_stop is 1 under row 2: the stop rule is met by the fleet numbers (5 of 20 against 2000).", met(func(x *policyIn) { x.withdrawn = true }), "HOLD_WITHDRAWN")
	g.c("stop_flag_under_not_applicable", "suggest_stop is 1 under row 3.", met(func(x *policyIn) { x.devProduct[0] ^= 1 }), "HOLD_NOT_APPLICABLE")
	g.c("stop_flag_under_already_current", "suggest_stop is 1 under row 4.", met(func(x *policyIn) { x.running = x.ver }), "HOLD_ALREADY_CURRENT")
	g.c("stop_flag_under_intermediate", "suggest_stop is 1 under row 5.", met(func(x *policyIn) { x.minCur = version{1, 2, 3, 5} }), "HOLD_NEEDS_INTERMEDIATE")
	g.c("stop_flag_under_denied", "suggest_stop is 1 under row 6.", met(func(x *policyIn) { x.groups, x.den = []string{"blocked"}, []string{"blocked"} }), "HOLD_DENIED_GROUP")
	g.c("stop_flag_under_not_in_audience", "suggest_stop is 1 under row 7.", met(func(x *policyIn) { x.only = []string{"pilot"} }), "HOLD_NOT_IN_AUDIENCE")
	g.c("stop_flag_under_attempts_exhausted", "suggest_stop is 1 under row 8.", met(func(x *policyIn) { x.failures = 3 }), "HOLD_ATTEMPTS_EXHAUSTED")
	g.c("stop_flag_under_backoff", "suggest_stop is 1 under row 9.", met(func(x *policyIn) { x.failures, x.lastFailure, x.backoff = 1, x.now-100, 3600 }), "HOLD_BACKOFF", 1003500)
	g.c("stop_flag_off_when_not_met", "suggest_stop is 0 under row 9 when the stop rule is not met (4 of 20 is not above 2000).", p(func(x *policyIn) {
		x.ended, x.failed, x.failures, x.lastFailure, x.backoff = 20, 4, 1, x.now-100, 3600
	}), "HOLD_BACKOFF", 1003500)
}
