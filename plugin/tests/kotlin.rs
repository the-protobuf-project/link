//! The kotlin target next to the others: the same digests as the c target, the same link.lock, no file without the target,
//! and every Kotlin golden file is listed in the Bazel package that compiles it (runtime-kotlin//link/tests/generated, when it is checked out;
//! LINK_RUNTIME_KOTLIN names the checkout, else ../../runtime-kotlin).

use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

/// The cases whose Kotlin golden files runtime-kotlin does not compile yet: a later package lists each in
/// link/tests/generated/BUILD.bazel and takes it out of this list. The list only shrinks, but for a new case. It was empty after
/// runtime-kotlin listed the Kotlin files of "updates" (link/LinkTable.kt and tpp/updates/v1/link/UpdatesLink.kt) there, in its commit 6ea3c23.
/// The three cases of the bench service were listed there on 2026-12-28, and the three of the starter with updates in one run in its commit e15ffe7.
/// The list is empty now. A case goes in when its Kotlin golden file exists here before runtime-kotlin lists it, and out when that package lists it (link#24).
const WAITING: &[&str] = &[];

fn tests() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests")
}

fn files(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(rd) = fs::read_dir(dir) else { return };
    for e in rd.flatten() {
        if e.path().is_dir() { files(&e.path(), out) } else { out.push(e.path()) }
    }
    out.sort();
}

/// The cases that have a Kotlin golden file.
fn kotlin_cases() -> Vec<String> {
    let mut v: Vec<String> = fs::read_dir(tests().join("cases"))
        .unwrap()
        .flatten()
        .map(|e| e.file_name().to_string_lossy().to_string())
        .filter(|c| {
            let mut f = vec![];
            files(&tests().join("cases").join(c).join("golden"), &mut f);
            f.iter().any(|p| p.extension().is_some_and(|x| x == "kt"))
        })
        .collect();
    v.sort();
    v
}

/// Runs protoc with the plugin on a case, with its params but the targets replaced; returns the output directory.
fn generate(test: &str, case: &str, targets: &str) -> PathBuf {
    let dir = tests().join("cases").join(case);
    let out = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("kotlin-{test}-{case}-{}", targets.replace(',', "-")));
    let _ = fs::remove_dir_all(&out);
    fs::create_dir_all(&out).unwrap();
    let params = fs::read_to_string(dir.join("params")).unwrap();
    let mut toks = params.trim().split(',').skip(1).skip_while(|t| !t.contains('=')).map(str::to_string).collect::<Vec<_>>();
    toks.insert(0, format!("target={targets}"));
    let mut protos = vec![];
    files(&dir.join("proto"), &mut protos);
    let protoc = env::var("PROTOC").unwrap_or("/opt/homebrew/bin/protoc".into());
    let r = Command::new(protoc)
        .current_dir(&dir)
        .arg(format!("--plugin=protoc-gen-link={}", env!("CARGO_BIN_EXE_protoc-gen-link")))
        .args(["-I", "proto", "-I"])
        .arg(tests().join("common"))
        .arg(format!("--link_out={}", out.display()))
        .arg(format!("--link_opt={}", toks.join(",")))
        .args(protos.iter().map(|p| p.strip_prefix(dir.join("proto")).unwrap()))
        .output()
        .unwrap();
    assert!(r.status.success(), "{case}: {}", String::from_utf8_lossy(&r.stderr));
    out
}

/// Every 0xHHHHHHHHu literal of the text, in order.
fn hexes(text: &str) -> Vec<String> {
    let t: Vec<&str> = text.split(|c: char| !c.is_ascii_alphanumeric()).collect();
    t.into_iter().filter(|w| w.len() == 11 && w.starts_with("0x") && w.ends_with('u')).map(String::from).collect()
}

/// The text after the first needle up to the next end.
fn after<'a>(text: &'a str, needle: &str, end: char) -> &'a str {
    let rest = &text[text.find(needle).unwrap_or_else(|| panic!("no {needle}")) + needle.len()..];
    &rest[..rest.find(end).unwrap()]
}

/// (n, d(0)..d(n), schema) of a service as the c target writes it.
fn from_c(h: &str, c: &str) -> (String, Vec<String>, Vec<String>) {
    let n = after(h, "_N ", 'u').trim().to_string();
    (n, hexes(after(c, "_prefix_digests[", '}')), hexes(after(h, "_SCHEMA_DIGEST ", '\n')))
}

/// The same from the Kotlin file.
fn from_kotlin(k: &str) -> (String, Vec<String>, Vec<String>) {
    let n = after(k, "NAMES_COUNT: Int = ", '\n').to_string();
    (n, hexes(after(k, "NAMES_DIGESTS: List<UInt> =", ')')), hexes(after(k, "SCHEMA_DIGEST: UInt = ", '\n')))
}

#[test]
fn kotlin_numbers_are_the_numbers_of_the_c_target() {
    let cases = kotlin_cases();
    assert!(cases.len() >= 10, "{cases:?}");
    let mut seen = 0;
    for case in cases {
        let out = generate("numbers", &case, "c,kotlin");
        let (mut c, mut k, mut table) = (vec![], vec![], None);
        let mut all = vec![];
        files(&out, &mut all);
        for f in &all {
            let name = f.to_string_lossy().to_string();
            if let Some(stem) = name.strip_suffix(".link.c") {
                let h = fs::read_to_string(format!("{stem}.link.h")).unwrap();
                c.push(from_c(&h, &fs::read_to_string(f).unwrap()));
            } else if name.ends_with(".kt") {
                let text = fs::read_to_string(f).unwrap();
                // The table unit of api=service has the numbers of the whole link; a service file of api=service has none, so the
                // numbers of every service are those of the table (tests/table.rs compares the table with the C table unit).
                if text.contains("public fun check(link: Link)") {
                    table = Some(from_kotlin(&text));
                } else if text.contains("NAMES_COUNT: Int = ") {
                    k.push(from_kotlin(&text));
                }
            }
        }
        if let Some(t) = table {
            k = vec![t; c.len()];
        }
        c.sort();
        k.sort();
        assert!(!c.is_empty() && c[0].1.len() > 1 && !c[0].2.is_empty(), "{case}: nothing read from the c files: {c:?}");
        assert_eq!(c, k, "{case}: the digests of the kotlin files are not those of the c files");
        seen += k.len();
    }
    assert!(seen >= 12, "only {seen} services compared");
}

#[test]
fn the_kotlin_target_does_not_change_link_lock() {
    for case in kotlin_cases() {
        let (without, with) = (generate("lock", &case, "c"), generate("lock", &case, "c,kotlin"));
        assert_eq!(fs::read(without.join("link.lock")).unwrap(), fs::read(with.join("link.lock")).unwrap(), "{case}: link.lock differs");
    }
}

#[test]
fn no_kotlin_file_without_the_target() {
    let out = generate("without", "thermometer", "c,cpp,contract");
    let mut all = vec![];
    files(&out, &mut all);
    assert!(all.iter().all(|f| f.extension().is_none_or(|x| x != "kt")), "{all:?}");
    let with = generate("without", "thermometer", "kotlin");
    let mut got = vec![];
    files(&with, &mut got);
    let names: Vec<String> = got.iter().map(|f| f.strip_prefix(&with).unwrap().display().to_string()).collect();
    assert_eq!(names, ["acme/thermo/v1/link/ThermometerLink.kt", "link.lock"]);
}

#[test]
fn every_kotlin_golden_file_is_listed_in_the_bazel_package() {
    let beside = concat!(env!("CARGO_MANIFEST_DIR"), "/../../runtime-kotlin");
    let root = PathBuf::from(env::var("LINK_RUNTIME_KOTLIN").unwrap_or(beside.into()));
    let build = root.join("link/tests/generated/BUILD.bazel");
    let Ok(text) = fs::read_to_string(&build) else {
        eprintln!(
            "kotlin golden list SKIPPED: {} is not checked out; set LINK_RUNTIME_KOTLIN to the runtime-kotlin checkout",
            build.display()
        );
        return;
    };
    for case in kotlin_cases() {
        let waits = WAITING.contains(&case.as_str());
        let golden = tests().join("cases").join(&case).join("golden");
        let mut f = vec![];
        files(&golden, &mut f);
        for p in f.iter().filter(|p| p.extension().is_some_and(|x| x == "kt")) {
            let rel = p.strip_prefix(&golden).unwrap().display().to_string();
            let listed = text.contains(&format!("\"{case}\"")) && text.contains(&format!("\"{rel}\""));
            if waits {
                assert!(!listed, "{case} is in {}: take it out of WAITING in tests/kotlin.rs", build.display());
            } else {
                assert!(listed, "{case}/{rel} is not in {}", build.display());
            }
        }
    }
}
