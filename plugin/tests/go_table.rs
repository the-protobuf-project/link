//! The go target needs no Go runtime here: the goldens are gofmt-clean, and the numbers of the Go table unit and of the Go service
//! files are those of the Kotlin and C ones for the same protos and the same link.yaml (generator.md 12.15, "The same numbers").

mod support;

use std::path::{Path, PathBuf};
use std::{fs, process::Command};
use support::go::{find, generate, scratch};

fn cases() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases")
}

#[test]
fn the_go_goldens_are_gofmt_clean() {
    if Command::new("gofmt").arg("-h").output().is_err() {
        eprintln!("the_go_goldens_are_gofmt_clean SKIPPED: gofmt is not on PATH");
        return;
    }
    let mut n = 0;
    for e in fs::read_dir(cases()).unwrap().flatten().filter(|e| e.file_name().to_string_lossy().starts_with("go_")) {
        for f in find(&e.path().join("golden"), ".go") {
            let path = e.path().join("golden").join(&f);
            let o = Command::new("gofmt").arg("-l").arg(&path).output().unwrap();
            assert!(o.status.success(), "{}: {}", path.display(), String::from_utf8_lossy(&o.stderr));
            assert!(o.stdout.is_empty(), "gofmt would change {}", path.display());
            n += 1;
        }
    }
    assert!(n >= 12, "only {n} Go goldens");
}

/// A copy of the case with a link.yaml that also has go_packages for each of its protos; returns its directory.
fn with_go_packages(case: &str, work: &Path) -> PathBuf {
    let dir = work.join(case);
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    let src = cases().join(case);
    support::sh(work, "cp", &support::s(&["-R", &src.join("proto").display().to_string(), &dir.display().to_string()]));
    let mut yaml = fs::read_to_string(src.join("link.yaml")).unwrap();
    yaml.push_str("go_packages:\n");
    for (n, p) in find(&dir.join("proto"), ".proto").iter().enumerate() {
        yaml.push_str(&format!("  {}: example.test/gen/p{n};p{n}\n", p.display()));
    }
    fs::write(dir.join("link.yaml"), yaml).unwrap();
    dir
}

/// The numbers after "NAME = " of a Go constant line.
fn go_const(text: &str, name: &str) -> String {
    let l = text.lines().find(|l| l.starts_with(&format!("const {name} "))).unwrap_or_else(|| panic!("no {name}"));
    l.split("= ").nth(1).unwrap().trim().to_string()
}

fn go_digests(text: &str) -> Vec<u32> {
    let body = text.split("var NamesDigests = []uint32{").nth(1).unwrap().split('}').next().unwrap();
    body.split(',').map(str::trim).filter(|d| !d.is_empty()).map(|d| u32::from_str_radix(&d[2..], 16).unwrap()).collect()
}

fn hex(s: &str) -> u32 {
    u32::from_str_radix(s.trim_start_matches("0x").trim_end_matches('u'), 16).unwrap()
}

/// The (method, id) pairs of the ids that a Go service file writes: the constants NAMEPORTID, with the service name taken off.
fn go_ids(files: &[String]) -> Vec<(String, u32)> {
    let mut v = vec![];
    for t in files {
        let svc = t.lines().find(|l| l.starts_with("type ") && l.ends_with(" struct {")).unwrap().split(' ').nth(1).unwrap().to_string();
        for l in t.lines().filter(|l| l.starts_with(&format!("const {svc}")) && l.contains("ID = ")) {
            let (name, id) = l["const ".len() + svc.len()..].split_once("ID = ").unwrap();
            v.push((name.to_uppercase(), id.parse().unwrap()));
        }
    }
    v.sort();
    v
}

/// The (method, id) pairs of the Kotlin service files: the constants NAME_ID, with the method in upper snake case.
fn kt_ids(files: &[String]) -> Vec<(String, u32)> {
    let mut v = vec![];
    for t in files {
        for l in t.lines().filter(|l| l.contains("const val ") && l.contains("_ID: Int = ")) {
            let (name, id) = l.split("const val ").nth(1).unwrap().split_once("_ID: Int = ").unwrap();
            v.push((name.replace('_', ""), id.trim().parse().unwrap()));
        }
    }
    v.sort();
    v
}

#[test]
fn the_go_table_has_the_numbers_of_the_kotlin_and_c_tables() {
    for case in ["starter", "two_services_one_package", "two_services_two_packages"] {
        let s = scratch(case);
        let dir = with_go_packages(case, &s.0);
        let out = s.0.join("out");
        fs::create_dir_all(&out).unwrap();
        generate(&dir, &format!("target=go+kotlin+c,config={}/link.yaml,api=service", dir.display()), &out).unwrap();
        let read = |p: PathBuf| fs::read_to_string(&p).unwrap_or_else(|e| panic!("{}: {e}", p.display()));
        let go = read(out.join("link/link.table.go"));
        let kt = read(out.join("link/LinkTable.kt"));
        let ch = read(out.join("link.table.h"));
        let kt_val = |name: &str| kt.lines().find(|l| l.contains(&format!("val {name}:"))).unwrap().split("= ").nth(1).unwrap().to_string();
        let c_def = |suffix: &str| {
            let l = ch.lines().find(|l| l.starts_with("#define ") && l.split(' ').nth(1).is_some_and(|n| n.ends_with(suffix))).unwrap();
            l.split(' ').nth(2).unwrap().to_string()
        };
        assert_eq!(go_const(&go, "NamesCount"), kt_val("NAMES_COUNT"), "{case}: count");
        assert_eq!(go_const(&go, "NamesCount") + "u", c_def("_N"), "{case}: count in C");
        assert_eq!(hex(&go_const(&go, "SchemaDigest")), hex(&kt_val("SCHEMA_DIGEST")), "{case}: schema digest");
        assert_eq!(hex(&go_const(&go, "SchemaDigest")), hex(&c_def("_SCHEMA_DIGEST")), "{case}: schema digest in C");
        let body = kt.split("NAMES_DIGESTS: List<UInt> =").nth(1).unwrap().split(')').next().unwrap();
        let kt_digests: Vec<u32> = body.split(|c: char| !c.is_ascii_alphanumeric()).filter(|d| d.starts_with("0x")).map(hex).collect();
        assert_eq!(go_digests(&go), kt_digests, "{case}: names digests");
        assert_eq!(*go_digests(&go).last().unwrap(), hex(&c_def("_NAMES_DIGEST")), "{case}: names digest in C");
        for k in ["ChannelsNeeded", "MaxMessage", "StreamWindowNeeded"] {
            let up = k.chars().fold(String::new(), |a, c| {
                if c.is_uppercase() && !a.is_empty() { format!("{a}_{c}") } else { format!("{a}{}", c.to_ascii_uppercase()) }
            });
            assert_eq!(go_const(&go, k), kt_val(&up), "{case}: {k}");
        }
        let text = |suffix: &str| find(&out, suffix).iter().map(|f| read(out.join(f))).collect::<Vec<_>>();
        let (gs, ks) = (text(".link.go"), text("Link.kt"));
        assert!(!gs.is_empty() && !ks.is_empty(), "{case}: no service files");
        assert_eq!(go_ids(&gs), kt_ids(&ks), "{case}: ids of the methods");
        assert_eq!(
            read(out.join("link.lock")).lines().filter(|l| l.contains("id:")).count() as u32 + 0,
            go_ids(&gs).len() as u32,
            "{case}: lock entries"
        );
    }
}
