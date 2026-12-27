//! The starter example is a golden case: the copies of its proto and link.yaml under tests/cases are byte for byte those of
//! examples/starter, so a change to the example is a change to the golden test, and the other way round.

use std::fs;
use std::path::{Path, PathBuf};

/// The cases that hold a copy of examples/starter.
const COPIES: &[&str] = &["starter", "starter_device", "starter_host", "starter_nanopb"];

fn files(dir: &Path, out: &mut Vec<PathBuf>) {
    for e in fs::read_dir(dir).unwrap().flatten() {
        if e.path().is_dir() { files(&e.path(), out) } else { out.push(e.path()) }
    }
    out.sort();
}

#[test]
fn the_copies_of_the_starter_are_the_example_byte_for_byte() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let example = manifest.join("../examples/starter");
    let mut want = vec![];
    files(&example.join("proto"), &mut want);
    assert!(!want.is_empty(), "no proto under {}", example.display());
    for case in COPIES {
        let dir = manifest.join("tests/cases").join(case);
        let mut got = vec![];
        files(&dir.join("proto"), &mut got);
        let rel = |v: &[PathBuf], base: &Path| v.iter().map(|p| p.strip_prefix(base).unwrap().to_path_buf()).collect::<Vec<_>>();
        assert_eq!(rel(&got, &dir.join("proto")), rel(&want, &example.join("proto")), "{case}: the protos differ");
        for (a, b) in got.iter().zip(&want) {
            assert_eq!(fs::read(a).unwrap(), fs::read(b).unwrap(), "{case}: {} differs from the example", a.display());
        }
        assert_eq!(fs::read(dir.join("link.yaml")).unwrap(), fs::read(example.join("link.yaml")).unwrap(), "{case}: link.yaml differs");
    }
}
