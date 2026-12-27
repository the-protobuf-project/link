//! The same input through protoc and through kiln must give the same output, byte for byte: every case of tests/cases, the
//! facts of the Context against a facts file, and edition 2023 and 2024 files that hold a service. A missing compiler
//! skips the test with a message on stderr (LINK_COMPARE_REQUIRE=1 makes it a failure; PROTOC and LINK_KILN name the programs).

mod support;

use std::path::{Path, PathBuf};
use std::{env, fs};
use support::compilers::{Input, Tools, kiln, protoc, tools, tree};

fn manifest() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
}

fn scratch(name: &str) -> PathBuf {
    let d = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("compilers").join(name);
    let _ = fs::remove_dir_all(&d);
    fs::create_dir_all(&d).unwrap();
    d
}

fn protos_in(dir: &Path) -> Vec<String> {
    let mut v = vec![];
    for e in fs::read_dir(dir).unwrap().flatten() {
        let p = e.path();
        let name = e.file_name().to_string_lossy().into_owned();
        if p.is_dir() {
            v.extend(protos_in(&p).into_iter().map(|f| format!("{name}/{f}")))
        } else if name.ends_with(".proto") {
            v.push(name)
        }
    }
    v.sort();
    v
}

/// The input of a case, run in the case's own directory as golden.rs does.
fn input<'a>(dir: &'a Path, params: String) -> Input<'a> {
    let protos = protos_in(&dir.join("proto")).into_iter().map(|f| format!("proto/{f}")).collect();
    let mut includes: Vec<PathBuf> = vec!["proto".into(), manifest().join("tests/common")];
    if dir.join("lib").is_dir() {
        includes.push("lib".into());
    }
    Input { cwd: dir, includes, protos, params }
}

/// Compares two output trees; the differences are the Err.
fn same(a: &Path, b: &Path) -> Result<(), String> {
    let (x, y) = (tree(a), tree(b));
    if x.is_empty() {
        return Err("no file written".into());
    }
    let names = |m: &std::collections::BTreeMap<PathBuf, Vec<u8>>| m.keys().map(|k| k.display().to_string()).collect::<Vec<_>>();
    if names(&x) != names(&y) {
        return Err(format!("files differ: protoc {:?}, kiln {:?}", names(&x), names(&y)));
    }
    match x.iter().find(|(k, v)| y[*k] != **v) {
        Some((k, _)) => Err(format!("{} differs", k.display())),
        None => Ok(()),
    }
}

fn compare(t: &Tools, i: &Input, tag: &str, expect_error: bool) -> Result<(), String> {
    let (a, b) = (scratch(&format!("{tag}-protoc")), scratch(&format!("{tag}-kiln")));
    match (protoc(t, i, &a), kiln(t, i, &b), expect_error) {
        (Ok(_), Ok(_), false) => same(&a, &b),
        (Err(p), Err(k), true) => {
            let msg = p.lines().find_map(|l| l.split("--link_out: ").nth(1)).ok_or(format!("protoc: {p}"))?;
            if k.contains(msg.trim()) { Ok(()) } else { Err(format!("kiln does not say \"{msg}\": {k}")) }
        }
        (p, k, e) => Err(format!("expected error {e}; protoc {:?}, kiln {:?}", p.err(), k.err())),
    }
}

fn cases() -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = fs::read_dir(manifest().join("tests/cases")).unwrap().flatten().map(|e| e.path()).collect();
    v.sort();
    v
}

fn report(what: &str, bad: Vec<String>) {
    assert!(bad.is_empty(), "{what}: {} differ:\n{}", bad.len(), bad.join("\n"));
}

#[test]
fn every_case_gives_the_same_output_under_protoc_and_kiln() {
    let Some(t) = tools("every_case") else { return };
    let mut bad = vec![];
    for dir in cases() {
        let name = dir.file_name().unwrap().to_string_lossy().into_owned();
        let params = fs::read_to_string(dir.join("params")).unwrap().trim().to_string();
        let error = dir.join("golden/error.txt").exists();
        if let Err(e) = compare(&t, &input(&dir, params), &name, error) {
            bad.push(format!("{name}: {e}"));
        }
    }
    eprintln!("every_case: compared {} cases, {} differ", cases().len(), bad.len());
    report("cases", bad);
}

#[test]
fn facts_of_the_context_equal_facts_of_a_file() {
    let Some(t) = tools("facts") else { return };
    let mut bad = vec![];
    for dir in cases().into_iter().filter(|d| !d.join("golden/error.txt").exists()) {
        let name = dir.file_name().unwrap().to_string_lossy().into_owned();
        let params = fs::read_to_string(dir.join("params")).unwrap().trim().to_string();
        if params.contains("facts=") {
            continue;
        }
        let (a, b) = (scratch(&format!("{name}-ffile")), scratch(&format!("{name}-fctx")));
        let file = scratch(&format!("{name}-facts")).join("facts.json");
        let i = input(&dir, params.clone());
        let mut c = std::process::Command::new(&t.kiln);
        c.current_dir(&dir).arg(format!("--emit=facts={}", file.display()));
        for d in &i.includes {
            c.arg("-I").arg(d);
        }
        if !c.args(&i.protos).output().unwrap().status.success() {
            bad.push(format!("{name}: kiln --emit=facts failed"));
            continue;
        }
        let r = protoc(&t, &input(&dir, format!("{params},facts={}", file.display())), &a)
            .and_then(|_| kiln(&t, &input(&dir, format!("{params},facts=context")), &b));
        if let Err(e) = r.map_err(|e| e.to_string()).and_then(|_| same(&a, &b)) {
            bad.push(format!("{name}: {e}"));
        }
    }
    report("facts", bad);
}

/// A service in a file of the given edition: a proto3 service file cannot hold it, and kiln's lint asks proto3 of such a
/// file (core::0191::proto-version), so these files are written here and not kept in tests/cases.
fn edition_service(edition: &str) -> String {
    format!(
        "edition = \"{edition}\";\npackage ed.v1;\nimport \"buf/validate/validate.proto\";\noption features.field_presence = IMPLICIT;\n\
         service Dev {{ rpc Push(Frame) returns (Ack); }}\n\
         enum Mode {{ option features.enum_type = CLOSED; MODE_A = 0; MODE_B = 1; }}\n\
         message Inner {{ int32 v = 1 [features.field_presence = EXPLICIT, (buf.validate.field).int32 = {{gte: 0, lte: 9}}]; }}\n\
         message Ack {{ bool ok = 1; }}\n\
         message Frame {{\n  Mode mode = 1 [features.field_presence = EXPLICIT];\n  Inner inner = 2 [features.message_encoding = DELIMITED];\n\
           oneof pick {{ int32 a = 3 [(buf.validate.field).int32 = {{gte: 0, lte: 9}}]; bool b = 4; }}\n}}\n"
    )
}

#[test]
fn editions_2023_and_2024_with_a_service_give_the_same_output() {
    let Some(t) = tools("edition_service") else { return };
    let mut bad = vec![];
    for ed in ["2023", "2024"] {
        let dir = scratch(&format!("ed{ed}-src"));
        fs::write(dir.join("dev.proto"), edition_service(ed)).unwrap();
        let i = Input {
            cwd: &dir,
            includes: vec![".".into(), manifest().join("tests/common")],
            protos: vec!["dev.proto".into()],
            params: "target=c+cpp+contract+kotlin".into(),
        };
        if let Err(e) = compare(&t, &i, &format!("ed{ed}"), false) {
            bad.push(format!("edition {ed}: {e}"));
        }
    }
    report("editions", bad);
}

#[test]
fn an_edition_file_and_its_proto3_twin_have_the_same_output() {
    let g = |c: &str| tree(&manifest().join("tests/cases").join(c).join("golden"));
    assert!(!g("ed2023_equal").is_empty());
    assert_eq!(g("ed2023_equal"), g("proto3_equal"), "same wire format: same ids, digests, sizes, lock and code");
}
