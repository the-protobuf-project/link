//! The golden Go files of the go_* cases compile and pass go vet against the real runtime: a temporary module replaces the runtime
//! by LINK_GO_RUNTIME, and stand-in packages hold the payload types (generator.md 12.15, "Tests"). Skipped with one line without
//! LINK_GO_RUNTIME; LINK_GO_REQUIRE=1 makes that a failure.

mod support;

use std::path::{Path, PathBuf};
use std::{collections::BTreeSet, fs};
use support::go::{find, go, module, runtime, scratch};

fn cases() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases")
}

/// Writes one stand-in package for each import of the module that a generated file makes, with every type the file names from it.
fn stand_ins(root: &Path, text: &str) {
    let mut imports = vec![];
    for l in text.lines().filter(|l| l.contains(" \"example.test/gen/")) {
        let (alias, path) = l.trim().split_once(' ').unwrap();
        imports.push((alias.to_string(), path.trim_matches('"').trim_start_matches("example.test/gen/").to_string()));
    }
    for (alias, path) in imports {
        let mut types = BTreeSet::new();
        for part in text.split(&format!("*{alias}.")).skip(1) {
            types.insert(part.chars().take_while(|c| c.is_alphanumeric() || *c == '_').collect::<String>());
        }
        let body: String = types.iter().map(|t| format!("type {t} struct{{}}\n")).collect();
        let dir = root.join(&path);
        fs::create_dir_all(&dir).unwrap();
        let old = fs::read_to_string(dir.join("stub.go")).unwrap_or_default();
        let old_types: String = old.lines().skip(2).map(|l| format!("{l}\n")).collect();
        let all: BTreeSet<String> = (old_types + &body).lines().map(String::from).collect();
        fs::write(dir.join("stub.go"), format!("package {alias}\n\n{}\n", all.into_iter().collect::<Vec<_>>().join("\n"))).unwrap();
    }
}

#[test]
fn the_go_goldens_compile_and_pass_go_vet() {
    let Some(rt) = runtime("the_go_goldens_compile_and_pass_go_vet") else { return };
    let mut n = 0;
    let mut names: Vec<_> = fs::read_dir(cases()).unwrap().flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    names.sort();
    for case in names.iter().filter(|c| c.starts_with("go_")) {
        let golden = cases().join(case).join("golden");
        let files = find(&golden, ".go");
        if files.is_empty() {
            continue;
        }
        let s = scratch(&format!("vet-{case}"));
        module(&s.0, &rt);
        for f in &files {
            let to = s.0.join(f);
            fs::create_dir_all(to.parent().unwrap()).unwrap();
            fs::copy(golden.join(f), &to).unwrap();
            stand_ins(&s.0, &fs::read_to_string(&to).unwrap());
        }
        go(&s.0, &["vet", "./..."]).unwrap_or_else(|e| panic!("{case}: {e}"));
        n += 1;
    }
    assert!(n >= 7, "only {n} cases were vetted");
}
