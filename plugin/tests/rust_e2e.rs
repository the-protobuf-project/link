//! The device and the host of one proto, generated with role=device and role=host, run against each other over the memory transport
//! of runtime-rs: publish and subscribe, call and serve, the three stream shapes, a deadline, a cancel and two services on one link
//! (tests/e2e/rust). The payload types are written by hand and the codec is a few lines. Skipped with one line without
//! LINK_RUST_RUNTIME; LINK_RUST_REQUIRE=1 makes that a failure.

mod support;

use std::fs;
use std::path::PathBuf;
use support::go::{find, generate};
use support::rust::{cargo, krate, runtime, scratch};

#[test]
fn the_device_and_the_host_talk_over_the_memory_transport() {
    let Some(rt) = runtime("the_device_and_the_host_talk_over_the_memory_transport") else { return };
    let fixture = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/e2e/rust");
    let s = scratch("e2e");
    let root = s.0.join("crate");
    fs::create_dir_all(&root).unwrap();
    krate(&root, &rt, "tokio = { version = \"1\", features = [\"rt-multi-thread\", \"macros\", \"time\", \"sync\"] }\n");
    for f in ["main.rs", "checks.rs", "more.rs", "serve.rs", "pb.rs"] {
        fs::copy(fixture.join(f), root.join("src").join(f)).unwrap();
    }
    for role in ["device", "host"] {
        let dir = s.0.join(role);
        fs::create_dir_all(&dir).unwrap();
        support::sh(&s.0, "cp", &support::s(&["-R", &fixture.join("proto").display().to_string(), &dir.display().to_string()]));
        let rules = format!("services:\n  - match: \"acme.meter.v1.*\"\n    rust_dir: {role}\ntable:\n  name: acme\n  rust_dir: {role}\n");
        fs::write(dir.join("link.yaml"), fs::read_to_string(fixture.join("link.yaml")).unwrap() + &rules).unwrap();
        let out = s.0.join(format!("out-{role}"));
        fs::create_dir_all(&out).unwrap();
        generate(&dir, &format!("target=rust,config={}/link.yaml,api=service,role={role}", dir.display()), &out).unwrap();
        for f in find(&out, ".rs") {
            fs::create_dir_all(root.join("src").join(&f).parent().unwrap()).unwrap();
            fs::copy(out.join(&f), root.join("src").join(&f)).unwrap();
        }
        fs::write(root.join("src").join(role).join("mod.rs"), "pub mod acme_table;\npub mod device_link;\npub mod meter_link;\n").unwrap();
    }
    cargo(&root, &["build", "--bin", "gen-test"]).unwrap_or_else(|e| panic!("{e}"));
    let text = cargo(&root, &["run", "--quiet", "--bin", "gen-test"]).unwrap_or_else(|e| panic!("{e}"));
    eprintln!("{text}");
    assert_eq!(text.lines().filter(|l| l.starts_with("ok ")).count(), 12, "{text}");
    assert!(text.trim_end().ends_with("all ok"), "{text}");
}
