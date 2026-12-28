package main

// versions writes the cases that tell a reading of the 8-byte version as four unsigned fields (manifest.md sections 1 and 4) from a
// reading as one 64-bit integer or with signed types: the comparison of the offer against the running version, and the reading.
func (g *mgen) versions() {
	const A, DG = "ACCEPTED", "DOWNGRADE"
	run := func(v version) func(*device) { return func(d *device) { d.running = v } }
	to := func(v version) func(*manifest) { return func(m *manifest) { m.ver = v } }
	g.ok("valid_major_wins_over_build", "Version 2.0.0.0 over the running 1.2.3.4: the major decides. (Read as a 64-bit integer, the build 4 of the running version is the high part and the offer is lower.)", A,
		to(version{2, 0, 0, 0}), nil)
	g.ok("step7_downgrade_build_high", "1.2.3.4 is not above the running 1.3.0.0, though its build is higher.", DG, to(version{1, 2, 3, 4}), run(version{1, 3, 0, 0}))
	g.ok("valid_major_128_over_127", "Major 128 over 127: an unsigned byte; as a signed byte 128 is -128.", A, to(version{128, 0, 0, 0}), run(version{127, 9, 65535, 4294967295}))
	g.ok("step7_downgrade_major_127_from_128", "Major 127 under the running 128.", DG, to(version{127, 255, 65535, 4294967295}), run(version{128, 0, 0, 0}))
	g.ok("valid_major_255_over_254", "Major 255 over 254.", A, to(version{255, 0, 0, 0}), run(version{254, 255, 65535, 4294967295}))
	g.ok("valid_revision_32768_over_32767", "Revision 32768 over 32767: an unsigned 16-bit field.", A, to(version{1, 2, 32768, 0}), run(version{1, 2, 32767, 4294967295}))
	g.ok("step7_downgrade_revision_32767", "Revision 32767 under the running 32768.", DG, to(version{1, 2, 32767, 4294967295}), run(version{1, 2, 32768, 0}))
	g.ok("valid_build_2_31", "Build 2147483648 over 2147483647: an unsigned 32-bit field.", A, to(version{1, 2, 3, 2147483648}), run(version{1, 2, 3, 2147483647}))
	g.ok("step7_downgrade_build_2_31", "Build 2147483647 under the running 2147483648.", DG, to(version{1, 2, 3, 2147483647}), run(version{1, 2, 3, 2147483648}))
	g.ok("valid_minor_wins_over_revision", "1.3.0.0 over the running 1.2.65535.4294967295: the minor decides before the revision and the build.", A, to(version{1, 3, 0, 0}),
		run(version{1, 2, 65535, 4294967295}))
	g.ok("step7_min_version_major_128", "The running 1.2.3.4 is below min_current_version 128.0.0.0 (an unsigned major).", "MIN_VERSION", func(m *manifest) { m.minCur = version{128, 0, 0, 0} }, nil)
	g.ok("valid_running_is_minimum_build_high", "The running version equal to min_current_version, build 4294967295: not below.", A,
		func(m *manifest) { m.ver = version{2, 0, 0, 0}; m.minCur = version{1, 2, 3, 4294967295} }, run(version{1, 2, 3, 4294967295}))
	f := g.f
	ref := func(name, text string, v, min version) {
		m := g.bm
		m.ver, m.minCur = v, min
		f.note(text)
		f.add("fields", name, []kv{{"body", hexU(m.encode())}}, joinKV(readFields(m.encode())))
	}
	ref("fields_version_extremes", "The largest version, 255.255.65535.4294967295, and a minimum of 0.0.0.1: every byte of a field, in the order major, minor, revision, build.", version{255, 255, 65535, 4294967295}, version{0, 0, 0, 1})
	ref("fields_version_not_u64", "Version 1.0.0.0 and minimum 0.0.0.1: the bytes 0100000000000000 and 0000000001000000. Read as a 64-bit integer the second is larger; read as fields the first is.", version{1, 0, 0, 0}, version{0, 0, 0, 1})
}
