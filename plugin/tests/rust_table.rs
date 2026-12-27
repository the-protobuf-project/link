//! The rust target needs no Rust runtime here: the goldens are rustfmt-clean (when rustfmt is on PATH), and the numbers of the Rust
//! table unit and the ids of the Rust service files are those of the Go, Kotlin and C ones for the same protos and the same link.yaml
//! (generator.md 12.16, "The same numbers").

mod support;

use std::path::{Path, PathBuf};
use std::{fs, process::Command};
use support::go::{find, generate, scratch};

fn cases() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases")
}

#[test]
fn the_rust_goldens_are_rustfmt_clean() {
    if Command::new("rustfmt").arg("--version").output().is_err() {
        eprintln!("the_rust_goldens_are_rustfmt_clean SKIPPED: rustfmt is not on PATH");
        return;
    }
    // The default style of edition 2024: an empty configuration folder, so that no rustfmt.toml of the repository applies.
    let conf = scratch("rustfmt-conf");
    fs::write(conf.0.join("rustfmt.toml"), "edition = \"2024\"\n").unwrap();
    let mut n = 0;
    for e in fs::read_dir(cases()).unwrap().flatten().filter(|e| e.file_name().to_string_lossy().starts_with("rust_")) {
        for f in find(&e.path().join("golden"), ".rs") {
            let path = e.path().join("golden").join(&f);
            let o = Command::new("rustfmt").args(["--check", "--config-path"]).arg(&conf.0).arg(&path).output().unwrap();
            let text = String::from_utf8_lossy(&o.stdout) + String::from_utf8_lossy(&o.stderr);
            assert!(o.status.success(), "rustfmt would change {}:\n{text}", path.display());
            n += 1;
        }
    }
    assert!(n >= 14, "only {n} Rust goldens");
}

/// A copy of the case with a link.yaml that also has go_packages for each of its protos; returns its directory.
fn with_go_packages(case: &str, work: &Path) -> PathBuf {
    let dir = work.join(case);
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

fn hex(s: &str) -> u32 {
    u32::from_str_radix(s.trim().trim_start_matches("0x").trim_end_matches(['u', ',', ';']), 16).unwrap()
}

/// The value of `<keyword> NAME...= VALUE` on the line of text that starts with the keyword and the name.
fn value(text: &str, start: &str) -> String {
    let l = text.lines().find(|l| l.starts_with(start)).unwrap_or_else(|| panic!("no line starts with {start}"));
    l.split("= ").nth(1).unwrap().trim().trim_end_matches(';').to_string()
}

/// The hex numbers between the first `open` and the next `close` of text.
fn numbers(text: &str, open: &str, close: char) -> Vec<u32> {
    let body = text.split(open).nth(1).unwrap().split(close).next().unwrap();
    body.split(|c: char| !c.is_ascii_alphanumeric()).filter(|d| d.starts_with("0x")).map(hex).collect()
}

/// The (method, id) pairs of the constants `<prefix><NAME><infix> = N`, with the underscores of NAME taken off, sorted.
fn ids(files: &[String], prefix: &str, infix: &str) -> Vec<(String, u32)> {
    let mut v = vec![];
    for t in files {
        for l in t.lines().filter(|l| l.starts_with(prefix) && l.contains(infix)) {
            let (name, id) = l[prefix.len()..].split_once(infix).unwrap();
            let id = id.trim().trim_end_matches(';');
            v.push((name.replace('_', "").to_uppercase(), id.parse().unwrap()));
        }
    }
    v.sort();
    v
}

#[test]
fn the_rust_table_has_the_numbers_of_the_go_kotlin_and_c_tables() {
    for case in ["starter", "two_services_one_package", "two_services_two_packages"] {
        let s = scratch(&format!("table-{case}"));
        let dir = with_go_packages(case, &s.0);
        let out = s.0.join("out");
        fs::create_dir_all(&out).unwrap();
        generate(&dir, &format!("target=rust+go+kotlin+c,config={}/link.yaml,api=service", dir.display()), &out).unwrap();
        let read = |p: PathBuf| fs::read_to_string(&p).unwrap_or_else(|e| panic!("{}: {e}", p.display()));
        let (rs, go, kt, ch) = (
            read(out.join("link_table.rs")),
            read(out.join("link/link.table.go")),
            read(out.join("link/LinkTable.kt")),
            read(out.join("link.table.h")),
        );
        let kt_val = |name: &str| kt.lines().find(|l| l.contains(&format!("val {name}:"))).unwrap().split("= ").nth(1).unwrap().to_string();
        let c_def = |suffix: &str| {
            ch.lines()
                .find(|l| l.starts_with("#define ") && l.split(' ').nth(1).is_some_and(|n| n.ends_with(suffix)))
                .unwrap()
                .split(' ')
                .nth(2)
                .unwrap()
                .to_string()
        };
        let r = |name: &str| value(&rs, &format!("pub const {name}: "));
        let g = |name: &str| value(&go, &format!("const {name} "));
        assert_eq!(r("NAMES_COUNT"), g("NamesCount"), "{case}: count in Go");
        assert_eq!(r("NAMES_COUNT"), kt_val("NAMES_COUNT"), "{case}: count in Kotlin");
        assert_eq!(r("NAMES_COUNT") + "u", c_def("_N"), "{case}: count in C");
        for (rn, gn, kn) in [
            ("CHANNELS_NEEDED", "ChannelsNeeded", "CHANNELS_NEEDED"),
            ("MAX_MESSAGE", "MaxMessage", "MAX_MESSAGE"),
            ("STREAM_WINDOW_NEEDED", "StreamWindowNeeded", "STREAM_WINDOW_NEEDED"),
        ] {
            assert_eq!((r(rn), r(rn)), (g(gn), kt_val(kn)), "{case}: {rn}");
        }
        let schema = hex(&r("SCHEMA_DIGEST"));
        assert_eq!(
            (schema, schema, schema),
            (hex(&g("SchemaDigest uint32")), hex(&kt_val("SCHEMA_DIGEST")), hex(&c_def("_SCHEMA_DIGEST"))),
            "{case}: schema digest"
        );
        let digests = numbers(rs.split("pub const NAMES_DIGESTS").nth(1).unwrap(), "= [", ']');
        assert_eq!(digests, numbers(&go, "var NamesDigests = []uint32{", '}'), "{case}: names digests in Go");
        assert_eq!(digests, numbers(&kt, "NAMES_DIGESTS: List<UInt> =", ')'), "{case}: names digests in Kotlin");
        assert_eq!(*digests.last().unwrap(), hex(&c_def("_NAMES_DIGEST")), "{case}: names digest in C");
        let text = |suffix: &str| find(&out, suffix).iter().map(|f| read(out.join(f))).collect::<Vec<_>>();
        let (rf, kf, gf) = (text("_link.rs"), text("Link.kt"), text(".link.go"));
        let (rids, kids) = (ids(&rf, "pub const ", "_ID: u32 = "), ids(&kf, "    public const val ", "_ID: Int = "));
        assert!(!rids.is_empty(), "{case}: no ids");
        assert_eq!(rids, kids, "{case}: ids of the methods against Kotlin");
        let gids: Vec<(String, u32)> = gf
            .iter()
            .flat_map(|t| {
                let svc =
                    t.lines().find(|l| l.starts_with("type ") && l.ends_with(" struct {")).unwrap().split(' ').nth(1).unwrap().to_string();
                ids(std::slice::from_ref(t), &format!("const {svc}"), "ID = ")
            })
            .collect();
        let mut gids = gids;
        gids.sort();
        assert_eq!(rids, gids, "{case}: ids of the methods against Go");
        assert_eq!(read(out.join("link.lock")).lines().filter(|l| l.contains("id:")).count(), rids.len(), "{case}: lock entries");
    }
}
