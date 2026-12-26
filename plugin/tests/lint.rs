//! The protos of the editions cases pass "kiln -D warnings" with no rule turned off, as far as kiln can: an edition 2024 file
//! always gets core::0191::proto-version (the rule asks for proto3, and kiln 0.4.5 does not compile the extension of
//! google.protobuf.FeatureSet in a 2024 file, which is what exempts a 2023 file). The older cases test names, types and
//! Empty replies that the AIP rules refuse (see docs/generator.md, section 11.4); they are not listed here.
//! A missing kiln skips the test with a message (LINK_COMPARE_REQUIRE=1 makes it a failure).

mod support;

use std::path::PathBuf;
use std::process::Command;
use support::compilers::tools;

/// (case, the rules kiln may still report on it).
const CASES: [(&str, &[&str]); 10] = [
    ("ed2023_presence", &[]),
    ("ed2023_enums", &[]),
    ("ed2023_delimited", &[]),
    ("ed2023_delimited_file", &[]),
    ("ed2023_oneof", &[]),
    ("ed2023_equal", &[]),
    ("ed2023_error", &[]),
    ("proto3_equal", &[]),
    ("ed2024_visibility", &["core::0191::proto-version"]),
    ("ed2024_features", &["core::0191::proto-version"]),
];

/// The rule codes of the lines "error[code]: ..." and "warning[code]: ..." of kiln's output, sorted, without repeats.
fn rules(output: &str) -> Vec<String> {
    let mut v: Vec<String> = output
        .lines()
        .filter_map(|l| l.strip_prefix("error[").or_else(|| l.strip_prefix("warning[")))
        .filter_map(|l| l.split_once(']').map(|(c, _)| c.to_string()))
        .collect();
    v.sort();
    v.dedup();
    v
}

#[test]
fn the_edition_cases_pass_kiln_with_warnings_denied() {
    let Some(t) = tools("lint") else { return };
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests");
    let mut bad = vec![];
    for (case, allowed) in CASES {
        let dir = root.join("cases").join(case);
        let o = Command::new(&t.kiln)
            .current_dir(&dir)
            .env("KILN_LINT_CACHE", "off")
            .args(["-D", "warnings", "-I", "proto", "-I"])
            .arg(root.join("common"))
            .arg("proto")
            .output()
            .unwrap();
        let text = format!("{}{}", String::from_utf8_lossy(&o.stdout), String::from_utf8_lossy(&o.stderr));
        let got = rules(&text);
        if got != allowed {
            bad.push(format!("{case}: kiln reports {got:?}, expected {allowed:?}\n{text}"));
        }
        assert_eq!(o.status.success(), allowed.is_empty(), "{case}: exit status");
    }
    assert!(bad.is_empty(), "{}", bad.join("\n"));
}
