package main

import "fmt"

// probe finds a device_id whose bucket under the salt rel-1 is b.
func probe(b uint32) string {
	for i := 0; i < 2000000; i++ {
		if id := fmt.Sprintf("probe-%d", i); bucketOf("rel-1", id) == b {
			return id
		}
	}
	panic(fmt.Sprintf("no device with bucket %d", b))
}

// stagesAndEdges writes rules 13 to 16 of rollout.md section 4: the test group, the stages, and the edges of the percentage.
func (g *rgen) stagesAndEdges() {
	p := func(f func(*policyIn)) func(*policyIn) { return f }
	const OF, NS = "OFFER_IN_STAGE", "HOLD_NOT_IN_STAGE"
	late := stg(3600, 100, 7200, 10000)
	g.c("not_open", "Rule 14: no stage is open at 100 s; the first opens at 3600 s.", p(func(x *policyIn) { x.stages, x.now = late, 100 }), "HOLD_NOT_OPEN", 3600)
	g.c("not_open_last_second", "Rule 14: one second before the first stage.", p(func(x *policyIn) { x.stages, x.now = late, 3599 }), "HOLD_NOT_OPEN", 3600)
	g.c("test_group_before_open", "Rule 13: a test-group device is offered before any stage is open.", p(func(x *policyIn) {
		x.stages, x.now, x.test, x.groups = late, 100, []string{"office"}, []string{"office", "alpha"}
	}), "OFFER_TEST_GROUP")
	g.c("stage_opens_now", "The stage opens at exactly its open_at_s: it is open (bucket 2087 is not below 100).", p(func(x *policyIn) { x.stages, x.now = late, 3600 }), NS, 7200)
	g.c("day0_test_group_only", "The example of section 6 at day 0: stage 0 with 0 basis points; the device is not in it.", p(func(x *policyIn) { x.now = 0 }), NS, 86400)
	g.c("day0_test_group_offered", "The same at day 0 for a device of the test group.", p(func(x *policyIn) {
		x.now, x.test, x.groups = 0, []string{"office"}, []string{"office"}
	}), "OFFER_TEST_GROUP")
	g.c("test_group_beyond_stage", "A test-group device whose bucket is above the stage is still offered (rule 13 before 15).", p(func(x *policyIn) {
		x.now, x.test, x.groups = 90000, []string{"office"}, []string{"office"}
	}), "OFFER_TEST_GROUP")
	at := func(b uint32, now uint64) func(*policyIn) {
		id := probe(b)
		return func(x *policyIn) { x.devID, x.now = id, now }
	}
	g.c("day1_below_stage_1", "Day 1 (86400 s): stage 1 has 100 basis points; a device of bucket 50 is in.", p(at(50, 86400)), OF)
	g.c("day1_one_before", "One second before day 1: stage 0 still decides, 0 basis points.", p(at(50, 86399)), NS, 86400)
	g.c("day3_bucket_999", "Day 3 (259200 s): stage 2 has 1000 basis points; bucket 999 is in.", p(at(999, 259200)), OF)
	g.c("day3_bucket_1000", "Day 3: bucket 1000 is not below 1000.", p(at(1000, 259200)), NS, 604800)
	g.c("day3_keeps_earlier", "A device that was in at day 1 (bucket 50) is in at day 3: a larger percentage only adds devices.", p(at(50, 259200)), OF)
	g.c("last_stage_next_zero", "After the last stage opened and the device is not in it: next_eval_s is 0 (only a stage below 10000 can leave it out).", p(func(x *policyIn) {
		x.stages, x.devID = stg(0, 100), probe(500)
	}), NS, 0)
	for _, e := range []struct {
		pct, bp uint64
		in, out []uint32
	}{{0, 0, nil, []uint32{0, 9999}}, {1, 100, []uint32{0, 99}, []uint32{100}}, {99, 9900, []uint32{9899}, []uint32{9900, 9999}}, {100, 10000, []uint32{0, 9999}, nil}} {
		for _, b := range e.in {
			g.c(fmt.Sprintf("edge_%d_percent_bucket_%d", e.pct, b), fmt.Sprintf("%d%% is %d basis points: bucket %d is below it, in.", e.pct, e.bp, b),
				p(func(x *policyIn) { x.stages, x.devID = stg(0, e.bp), probe(b) }), OF)
		}
		for _, b := range e.out {
			g.c(fmt.Sprintf("edge_%d_percent_bucket_%d", e.pct, b), fmt.Sprintf("%d%% is %d basis points: bucket %d is not below it, out (0 includes none).", e.pct, e.bp, b),
				p(func(x *policyIn) { x.stages, x.devID = stg(0, e.bp), probe(b) }), NS, 0)
		}
	}
}

// pauseAndStop writes rules 11 and 12 of rollout.md section 4 with the pause rule 20:500 and the stop rule 20:2000 of section 6.
func (g *rgen) pauseAndStop() {
	p := func(f func(*policyIn)) func(*policyIn) { return f }
	fleet := func(ended, failed uint32) func(*policyIn) {
		return func(x *policyIn) { x.ended, x.failed = ended, failed }
	}
	const PR, SR, OF = "HOLD_PAUSED_BY_FAILURE_RATE", "HOLD_STOPPED_BY_FAILURE_RATE", "OFFER_IN_STAGE"
	g.c("pause_rule_met", "Rule 12: 2 of 20 failed, 20000 is above 500 times 20 (10000); the stop rule (40000) is not met.", p(fleet(20, 2)), PR)
	g.c("pause_rule_equal", "Rule 12: 1 of 20 failed, 10000 is not above 10000: not met.", p(fleet(20, 1)), OF)
	g.c("pause_rule_under_sample", "19 of 19 failed, but the sample is under 20: neither rule is met.", p(fleet(19, 19)), OF)
	g.c("pause_flips_back", "2 of 40 failed, 20000 is not above 20000: the answer is back to an offer; nothing latches.", p(fleet(40, 2)), OF)
	g.c("stop_rule_met", "Rule 11: 5 of 20 failed, 50000 is above 2000 times 20 (40000); the pause rule is met too: rule 11 decides.", p(fleet(20, 5)), SR)
	g.c("stop_rule_equal", "Rule 11: 4 of 20 failed, 40000 is not above 40000: the stop rule is not met, the pause rule is.", p(fleet(20, 4)), PR)
	g.c("stop_rule_all_failed", "1000 of 1000 failed.", p(fleet(1000, 1000)), SR)
	g.c("stop_before_test_group", "Rules 11 and 13: the stop rule is met and the device is in a test group: rule 11 decides.", p(func(x *policyIn) {
		x.ended, x.failed, x.test, x.groups = 20, 5, []string{"office"}, []string{"office"}
	}), SR)
	g.c("pause_rule_before_test_group", "Rules 12 and 13: the pause rule is met and the device is in a test group: rule 12 decides.", p(func(x *policyIn) {
		x.ended, x.failed, x.test, x.groups = 20, 2, []string{"office"}, []string{"office"}
	}), PR)
	g.c("paused_before_stop_rule", "Rules 10 and 11: paused by the operator and the stop rule is met: rule 10 decides, and suggest_stop is 1 all the same (a fact about the fleet).", p(func(x *policyIn) {
		x.ended, x.failed, x.paused = 20, 5, true
	}), "HOLD_PAUSED")
}
