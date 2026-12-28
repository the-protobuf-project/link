//! The updates service is a golden case: the copies of its protos and link.yaml under tests/cases are byte for byte those of updates/,
//! so a change to the folder is a change to the golden test, and the other way round. The Go cases add a go_packages block to the end of
//! link.yaml (generator.md 12.15): the real Go package of the payload types is the owner's choice and is not in updates/link.yaml.

use std::fs;
use std::path::{Path, PathBuf};

/// The cases that hold a copy of updates/ with its link.yaml as it is.
const COPIES: &[&str] =
    &["updates", "updates_device", "updates_host", "updates_nanopb", "rust_updates", "rust_updates_device", "rust_updates_host"];

/// The cases whose link.yaml is the one of updates/ followed by the Go packages of the payload types.
const GO_COPIES: &[&str] = &["go_updates", "go_updates_device", "go_updates_host"];

fn files(dir: &Path, out: &mut Vec<PathBuf>) {
    for e in fs::read_dir(dir).unwrap().flatten() {
        if e.path().is_dir() { files(&e.path(), out) } else { out.push(e.path()) }
    }
    out.sort();
}

fn example() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../updates")
}

#[test]
fn the_copies_of_updates_are_the_folder_byte_for_byte() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let mut want = vec![];
    files(&example().join("proto"), &mut want);
    assert_eq!(want.len(), 5, "the five proto files of updates/proto");
    let yaml = fs::read(example().join("link.yaml")).unwrap();
    for case in COPIES.iter().chain(GO_COPIES) {
        let dir = manifest.join("tests/cases").join(case);
        let mut got = vec![];
        files(&dir.join("proto"), &mut got);
        let rel = |v: &[PathBuf], base: &Path| v.iter().map(|p| p.strip_prefix(base).unwrap().to_path_buf()).collect::<Vec<_>>();
        assert_eq!(rel(&got, &dir.join("proto")), rel(&want, &example().join("proto")), "{case}: the protos differ");
        for (a, b) in got.iter().zip(&want) {
            assert_eq!(fs::read(a).unwrap(), fs::read(b).unwrap(), "{case}: {} differs from updates/", a.display());
        }
        let have = fs::read(dir.join("link.yaml")).unwrap();
        if GO_COPIES.contains(case) {
            assert!(have.starts_with(&yaml), "{case}: link.yaml does not start with the one of updates/");
            let tail = String::from_utf8(have[yaml.len()..].to_vec()).unwrap();
            assert!(tail.contains("go_packages:") && tail.contains("tpp/updates/v1/calls.proto:"), "{case}: no go_packages: {tail}");
        } else {
            assert_eq!(have, yaml, "{case}: link.yaml differs");
        }
    }
}

#[test]
fn the_lock_of_the_folder_is_the_lock_of_the_golden_case() {
    let golden = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases/updates/golden/link.lock");
    assert_eq!(fs::read(example().join("link.lock")).unwrap(), fs::read(golden).unwrap(), "updates/link.lock differs from the golden lock");
}
