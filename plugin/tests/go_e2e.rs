//! The device and the host of one proto, generated with role=device and role=host, run against each other over the memory
//! transport of runtime-go: publish and subscribe, call and serve, the three stream shapes, a deadline, a cancel and two services on
//! one link (tests/e2e/go). The payload types are written by hand and the codec is the JSON codec of the runtime. Skipped with one
//! line without LINK_GO_RUNTIME; LINK_GO_REQUIRE=1 makes that a failure.

mod support;

use std::fs;
use std::path::PathBuf;
use support::go::{find, generate, go, module, runtime, scratch};

#[test]
fn the_device_and_the_host_talk_over_the_memory_transport() {
    let Some(rt) = runtime("the_device_and_the_host_talk_over_the_memory_transport") else { return };
    let fixture = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/e2e/go");
    let s = scratch("e2e");
    let root = s.0.join("module");
    fs::create_dir_all(&root).unwrap();
    module(&root, &rt);
    support::sh(&s.0, "cp", &support::s(&["-R", &fixture.join("pb").display().to_string(), &root.display().to_string()]));
    for f in ["main.go", "checks.go", "serve.go"] {
        fs::copy(fixture.join(f), root.join(f)).unwrap();
    }
    for role in ["device", "host"] {
        let dir = s.0.join(role);
        fs::create_dir_all(&dir).unwrap();
        support::sh(&s.0, "cp", &support::s(&["-R", &fixture.join("proto").display().to_string(), &dir.display().to_string()]));
        let rules = format!(
            "services:\n  - match: \"acme.meter.v1.*\"\n    go_package: {role}/link;{role}link\ntable:\n  name: acme\n  go_package: {role}/table;{role}table\n"
        );
        fs::write(dir.join("link.yaml"), fs::read_to_string(fixture.join("link.yaml")).unwrap() + &rules).unwrap();
        let out = s.0.join(format!("out-{role}"));
        fs::create_dir_all(&out).unwrap();
        generate(&dir, &format!("target=go,config={}/link.yaml,api=service,role={role}", dir.display()), &out).unwrap();
        for f in find(&out, ".go") {
            fs::create_dir_all(root.join(&f).parent().unwrap()).unwrap();
            fs::copy(out.join(&f), root.join(&f)).unwrap();
        }
    }
    go(&root, &["vet", "./..."]).unwrap_or_else(|e| panic!("{e}"));
    let text = go(&root, &["run", "."]).unwrap_or_else(|e| panic!("{e}"));
    eprintln!("{text}");
    assert_eq!(text.lines().filter(|l| l.starts_with("ok ")).count(), 11, "{text}");
    assert!(text.trim_end().ends_with("all ok"), "{text}");
}
