//! The golden Rust files of the rust_* cases compile against the real runtime: one temporary crate with a path dependency on runtime-rs
//! holds every golden as a module, and stand-in payload types at the paths that the files import (generator.md 12.16, "Tests").
//! The crate denies warnings and missing documentation. Skipped with one line without LINK_RUST_RUNTIME; LINK_RUST_REQUIRE=1 makes
//! that a failure.

mod support;

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::PathBuf;
use support::go::find;
use support::rust::{cargo, krate, runtime, scratch};

/// A module of stand-ins: its types and its modules.
#[derive(Default)]
struct Node {
    types: BTreeSet<String>,
    kids: BTreeMap<String, Node>,
}

impl Node {
    fn add(&mut self, path: &[&str]) {
        match path {
            [t] => {
                self.types.insert(t.to_string());
            }
            [m, rest @ ..] => self.kids.entry(m.to_string()).or_default().add(rest),
            [] => {}
        }
    }

    fn render(&self) -> String {
        let types: String = self.types.iter().map(|t| format!("/// A stand-in payload.\npub struct {t};\n")).collect();
        let kids: String = self.kids.iter().map(|(k, n)| format!("/// A stand-in module.\npub mod {k} {{\n{}}}\n", n.render())).collect();
        types + &kids
    }
}

fn cases() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases")
}

#[test]
fn the_rust_goldens_compile_against_the_runtime() {
    let Some(rt) = runtime("the_rust_goldens_compile_against_the_runtime") else { return };
    let s = scratch("check");
    krate(&s.0, &rt, "");
    let (mut tree, mut externs, mut mods, mut n) = (Node::default(), BTreeSet::new(), String::new(), 0);
    let mut names: Vec<_> = fs::read_dir(cases()).unwrap().flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    names.sort();
    for case in names.iter().filter(|c| c.starts_with("rust_")) {
        let golden = cases().join(case).join("golden");
        for f in find(&golden, ".rs") {
            let to = s.0.join("src/gen").join(case).join(&f);
            fs::create_dir_all(to.parent().unwrap()).unwrap();
            fs::copy(golden.join(&f), &to).unwrap();
            for l in fs::read_to_string(&to).unwrap().lines().filter_map(|l| l.strip_prefix("use ")) {
                let path = l.trim_end_matches(';').split(" as ").next().unwrap();
                if path.starts_with("std::") || path.starts_with("::link::") {
                    continue;
                }
                let parts: Vec<&str> = path.trim_start_matches("::").split("::").collect();
                if path.starts_with("::") {
                    externs.insert(parts[0].to_string());
                }
                tree.add(&parts[1..]);
            }
            mods.push_str(&format!("/// The golden {case}/{}.\n#[path = \"gen/{case}/{}\"]\npub mod m{n};\n", f.display(), f.display()));
            n += 1;
        }
    }
    assert!(n >= 14, "only {n} Rust goldens");
    let ext: String = externs.iter().map(|e| format!("extern crate self as {e};\n")).collect();
    let head = "#![deny(warnings, missing_docs)]\n//! The golden files of the rust cases and stand-in payloads.\n";
    fs::write(s.0.join("src/lib.rs"), format!("{head}{ext}{}{mods}", tree.render())).unwrap();
    cargo(&s.0, &["check", "--lib"]).unwrap_or_else(|e| panic!("{e}"));
}
