//! The bench service is a golden case: the copies of its proto and link.yaml under tests/cases are byte for byte those of
//! examples/bench, so a change to the folder is a change to the golden test, and the other way round. The Go cases add a go_packages
//! block to the end of link.yaml (generator.md 12.15): the real Go package of the payload types is the owner's choice and is not in
//! examples/bench/link.yaml.

use std::fs;
use std::path::{Path, PathBuf};

/// The cases that hold a copy of examples/bench with its link.yaml as it is.
const COPIES: &[&str] = &[
    "bench",
    "bench_device",
    "bench_host",
    "bench_nanopb",
    "kotlin_bench_device",
    "kotlin_bench_host",
    "rust_bench",
    "rust_bench_device",
    "rust_bench_host",
];

/// The cases whose link.yaml is the one of examples/bench followed by the Go package of the payload types.
const GO_COPIES: &[&str] = &["go_bench", "go_bench_device", "go_bench_host"];

fn files(dir: &Path, out: &mut Vec<PathBuf>) {
    for e in fs::read_dir(dir).unwrap().flatten() {
        if e.path().is_dir() { files(&e.path(), out) } else { out.push(e.path()) }
    }
    out.sort();
}

fn example() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../examples/bench")
}

#[test]
fn the_copies_of_bench_are_the_example_byte_for_byte() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let mut want = vec![];
    files(&example().join("proto"), &mut want);
    assert_eq!(want.len(), 1, "the one proto file of examples/bench/proto");
    let yaml = fs::read(example().join("link.yaml")).unwrap();
    for case in COPIES.iter().chain(GO_COPIES) {
        let dir = manifest.join("tests/cases").join(case);
        let mut got = vec![];
        files(&dir.join("proto"), &mut got);
        let rel = |v: &[PathBuf], base: &Path| v.iter().map(|p| p.strip_prefix(base).unwrap().to_path_buf()).collect::<Vec<_>>();
        assert_eq!(rel(&got, &dir.join("proto")), rel(&want, &example().join("proto")), "{case}: the protos differ");
        for (a, b) in got.iter().zip(&want) {
            assert_eq!(fs::read(a).unwrap(), fs::read(b).unwrap(), "{case}: {} differs from examples/bench", a.display());
        }
        let have = fs::read(dir.join("link.yaml")).unwrap();
        if GO_COPIES.contains(case) {
            assert!(have.starts_with(&yaml), "{case}: link.yaml does not start with the one of examples/bench");
            let tail = String::from_utf8(have[yaml.len()..].to_vec()).unwrap();
            assert!(tail.contains("go_packages:") && tail.contains("tpp/bench/v1/bench.proto:"), "{case}: no go_packages: {tail}");
        } else {
            assert_eq!(have, yaml, "{case}: link.yaml differs");
        }
    }
}

#[test]
fn the_lock_of_the_folder_is_the_lock_of_the_golden_case() {
    let golden = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases/bench/golden/link.lock");
    assert_eq!(
        fs::read(example().join("link.lock")).unwrap(),
        fs::read(golden).unwrap(),
        "examples/bench/link.lock differs from the golden lock"
    );
}
