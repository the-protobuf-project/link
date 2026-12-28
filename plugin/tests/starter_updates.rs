//! The starter and the updates service on ONE link are a golden case (generator.md 12.1 rule 7, 12.13): the copies of the two proto
//! folders under tests/cases are byte for byte those of examples/starter and updates/, so a change to a folder is a change to the
//! golden test, and the other way round. The link.yaml of a case is the starter's rules unchanged, then the rules of updates/link.yaml
//! with its channels 1, 2 and 3 moved to 4, 5 and 6 (the starter's stream is on channel 3); the Go cases add a go_packages block.

use std::fs;
use std::path::{Path, PathBuf};

/// The cases that hold a copy of both folders and the merged link.yaml as it is.
const COPIES: &[&str] = &[
    "starter_updates",
    "starter_updates_device",
    "starter_updates_host",
    "starter_updates_nanopb",
    "kotlin_starter_updates_device",
    "kotlin_starter_updates_host",
    "rust_starter_updates",
    "rust_starter_updates_device",
    "rust_starter_updates_host",
];

/// The cases whose link.yaml is the merged one followed by the Go packages of the payload types.
const GO_COPIES: &[&str] = &["go_starter_updates", "go_starter_updates_device", "go_starter_updates_host"];

fn files(dir: &Path, out: &mut Vec<PathBuf>) {
    for e in fs::read_dir(dir).unwrap().flatten() {
        if e.path().is_dir() { files(&e.path(), out) } else { out.push(e.path()) }
    }
    out.sort();
}

fn repo(path: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join(path)
}

/// The lines of a link.yaml after its "methods:" line.
fn methods(text: &str) -> String {
    let i = text.find("\nmethods:\n").expect("a methods: key") + "\nmethods:\n".len();
    text[i..].to_string()
}

/// The lines of a link.yaml after "services:" and before "methods:".
fn services(text: &str) -> String {
    let i = text.find("\nservices:\n").expect("a services: key") + "\nservices:\n".len();
    text[i..text.find("\nmethods:\n").unwrap() + 1].to_string()
}

#[test]
fn the_copies_are_the_two_folders_byte_for_byte() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let (mut want, mut starter, mut updates) = (vec![], vec![], vec![]);
    files(&repo("examples/starter/proto"), &mut starter);
    files(&repo("updates/proto"), &mut updates);
    assert_eq!((starter.len(), updates.len()), (1, 5));
    for (base, v) in [(repo("examples/starter/proto"), &starter), (repo("updates/proto"), &updates)] {
        for p in v {
            want.push((p.strip_prefix(&base).unwrap().to_path_buf(), fs::read(p).unwrap()));
        }
    }
    want.sort();
    for case in COPIES.iter().chain(GO_COPIES) {
        let dir = manifest.join("tests/cases").join(case).join("proto");
        let mut got = vec![];
        files(&dir, &mut got);
        let got: Vec<_> = got.iter().map(|p| (p.strip_prefix(&dir).unwrap().to_path_buf(), fs::read(p).unwrap())).collect();
        assert_eq!(got, want, "{case}: the protos differ from examples/starter/proto and updates/proto");
    }
}

#[test]
fn the_link_yaml_is_the_starter_rules_then_the_updates_rules_on_channels_4_5_6() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let starter = fs::read_to_string(repo("examples/starter/link.yaml")).unwrap();
    let updates = fs::read_to_string(repo("updates/link.yaml")).unwrap();
    let moved: String = methods(&updates)
        .lines()
        .map(|l| match l.trim() {
            "channel: 1" => l.replace("1", "4"),
            "channel: 2" => l.replace("2", "5"),
            "channel: 3" => l.replace("3", "6"),
            _ => l.to_string(),
        })
        .collect::<Vec<_>>()
        .join("\n");
    let want_methods = format!("{}\n{moved}", methods(&starter).trim_end());
    let pinned = services(&updates).replace(
        "    c_prefix: updates_link\n",
        "    c_prefix: updates_link\n    # The files keep the names of the updates-only run (tpp/updates/v1/updates.service.h): the library includes them by that name, and with\n    # two services in the run the default would be Updates.service.h (docs/generator.md 2.4, file_stem).\n    file_stem: tpp/updates/v1/updates\n",
    );
    let want_services = format!("{}{}", services(&starter), pinned);
    let mut first: Option<String> = None;
    for case in COPIES.iter().chain(GO_COPIES) {
        let have = fs::read_to_string(manifest.join("tests/cases").join(case).join("link.yaml")).unwrap();
        let body = if GO_COPIES.contains(case) {
            let (head, tail) = have.split_once("\n# The payload types").expect("go_packages block");
            assert!(
                tail.contains("go_packages:")
                    && tail.contains("tpp/updates/v1/calls.proto:")
                    && tail.contains("acme/thermo/v1/thermo.proto:")
            );
            format!("{head}\n")
        } else {
            have
        };
        let body = body.trim_end().to_string();
        assert_eq!(services(&body), want_services, "{case}: services");
        assert_eq!(methods(&body).trim_end(), want_methods.trim_end(), "{case}: methods");
        assert!(body.contains("max_message: 256"), "{case}: max_message");
        if let Some(f) = &first {
            assert_eq!(&body, f, "{case}: link.yaml differs from the first case");
        }
        first.get_or_insert(body);
    }
}

#[test]
fn every_case_has_the_same_lock() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases");
    let lock = fs::read(manifest.join("starter_updates/golden/link.lock")).unwrap();
    for case in COPIES.iter().chain(GO_COPIES).filter(|c| !c.ends_with("nanopb")) {
        assert_eq!(fs::read(manifest.join(case).join("golden/link.lock")).unwrap(), lock, "{case}: link.lock");
    }
}
