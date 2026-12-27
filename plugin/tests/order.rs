//! One run, one table (generator.md 12.13.1): the output of a run does not depend on the order of the files on the command line.
//! The services of the cases are in two files; the run is made in both orders and every output file, link.lock included, is compared.

mod support;

use std::fs;
use std::path::PathBuf;
use support::compilers::{Input, Tools, protoc, tools, tree};

fn run(t: &Tools, case: &str, protos: &[&str], tag: &str) -> std::collections::BTreeMap<PathBuf, Vec<u8>> {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let dir = manifest.join("tests/cases").join(case);
    let out = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("order").join(format!("{case}-{tag}"));
    let _ = fs::remove_dir_all(&out);
    let params = fs::read_to_string(dir.join("params")).unwrap();
    let input = Input {
        cwd: &dir,
        includes: vec!["proto".into(), manifest.join("tests/common")],
        protos: protos.iter().map(|p| format!("proto/{p}")).collect(),
        params,
    };
    protoc(t, &input, &out).unwrap_or_else(|e| panic!("{case} {tag}: {e}"));
    tree(&out)
}

#[test]
fn the_output_is_the_same_with_the_files_in_the_other_order() {
    let Some(t) = tools("order") else { return };
    let cases: [(&str, [&str; 2]); 2] = [
        ("two_services_one_package", ["acme/thermo/v1/thermo.proto", "acme/thermo/v1/device.proto"]),
        ("two_services_two_packages", ["acme/a/v1/thermo.proto", "acme/b/v1/thermo.proto"]),
    ];
    for (case, files) in cases {
        let (a, b) = (run(&t, case, &files, "forward"), run(&t, case, &[files[1], files[0]], "swapped"));
        assert!(a.len() > 8 && a.contains_key(&PathBuf::from("link.lock")), "{case}: the run wrote {} files", a.len());
        assert_eq!(a.keys().collect::<Vec<_>>(), b.keys().collect::<Vec<_>>(), "{case}: the files differ");
        for (k, v) in &a {
            assert_eq!(v, &b[k], "{case}: {} differs when the files are swapped", k.display());
        }
    }
}
