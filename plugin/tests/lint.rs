//! Lint of every proto under tests/: "kiln -D warnings" with no rule turned off on each case that is not listed in
//! tests/not_linted.txt (the only place that says why a case is not linted). A case or directory with protos that is in
//! neither set fails the test, so a new case cannot escape lint; a listed entry that no longer exists, or that now passes
//! lint, fails it too. A missing kiln skips the kiln runs with a message (LINK_COMPARE_REQUIRE=1 makes it a failure).

mod support;

use std::collections::BTreeSet;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use support::compilers::tools;

fn root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests")
}

/// The keys of not_linted.txt: "cases/NAME" or "common".
fn listed() -> BTreeSet<String> {
    let text = fs::read_to_string(root().join("not_linted.txt")).expect("tests/not_linted.txt");
    let mut keys = BTreeSet::new();
    for l in text.lines().filter(|l| !l.trim().is_empty() && !l.starts_with('#')) {
        let (key, reason) = l.split_once(" | ").unwrap_or_else(|| panic!("not_linted.txt: no \" | \" in: {l}"));
        assert!(!reason.trim().is_empty(), "not_linted.txt: no reason for {key}");
        assert!(keys.insert(key.trim().to_string()), "not_linted.txt: {key} twice");
    }
    keys
}

/// The key of every directory under tests/ that holds a .proto file: cases/NAME, or the first directory.
fn present() -> BTreeSet<String> {
    fn walk(dir: &Path, root: &Path, keys: &mut BTreeSet<String>) {
        for e in fs::read_dir(dir).unwrap().flatten() {
            let p = e.path();
            if p.is_dir() {
                walk(&p, root, keys);
            } else if p.extension().is_some_and(|x| x == "proto") {
                let parts: Vec<_> =
                    p.strip_prefix(root).unwrap().components().map(|c| c.as_os_str().to_string_lossy().into_owned()).collect();
                keys.insert(if parts[0] == "cases" { format!("cases/{}", parts[1]) } else { parts[0].clone() });
            }
        }
    }
    let mut keys = BTreeSet::new();
    walk(&root(), &root(), &mut keys);
    keys
}

/// Runs kiln -D warnings on a case; returns (passed, output).
fn lint(kiln: &Path, case: &str) -> (bool, String) {
    let lib = root().join(case).join("lib").is_dir();
    let o = Command::new(kiln)
        .current_dir(root().join(case))
        .env("KILN_LINT_CACHE", "off")
        .args(["-D", "warnings", "-I", "proto", "-I"])
        .arg(root().join("common"))
        .args(if lib { vec!["-I", "lib"] } else { vec![] })
        .arg("proto")
        .output()
        .unwrap();
    (o.status.success(), format!("{}{}", String::from_utf8_lossy(&o.stdout), String::from_utf8_lossy(&o.stderr)))
}

#[test]
fn every_proto_is_linted_or_listed_with_a_reason() {
    let (listed, present) = (listed(), present());
    let unknown: Vec<_> = present.difference(&listed).filter(|k| !k.starts_with("cases/")).collect();
    assert!(unknown.is_empty(), "protos outside cases/ and not listed in not_linted.txt: {unknown:?}");
    let gone: Vec<_> = listed.difference(&present).collect();
    assert!(gone.is_empty(), "not_linted.txt lists entries that do not exist: {gone:?}");
}

#[test]
fn the_linted_cases_pass_and_the_listed_cases_still_fail() {
    let Some(t) = tools("lint") else { return };
    let (listed, present) = (listed(), present());
    let (mut bad, mut linted) = (vec![], 0);
    for key in present.iter().filter(|k| k.starts_with("cases/")) {
        let (ok, text) = lint(&t.kiln, key);
        if listed.contains(key) {
            if ok {
                bad.push(format!("{key} passes lint: take it out of not_linted.txt"));
            }
        } else {
            linted += 1;
            if !ok {
                bad.push(format!("{key} fails kiln -D warnings (fix the proto, or list it in not_linted.txt with a reason):\n{text}"));
            }
        }
    }
    assert!(linted > 0, "no case is linted");
    assert!(bad.is_empty(), "{}", bad.join("\n"));
}
