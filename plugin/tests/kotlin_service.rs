//! The Kotlin service API (generator.md 12.5): the golden files of the cases kotlin_acme and kotlin_stream, for each role, say what
//! the members of the model say (ids, channels, deadlines, the port type of each side), and every import is sorted and used.

mod support;

use link_gen::emit::kotlin_service_class::port;
use link_gen::generate::model;
use link_gen::model::kotlin::path;
use link_gen::model::members::members;
use link_gen::opts::Role;
use std::{fs, path::PathBuf};
use support::request_of;

const ACME: &[&str] = &["acme/thermo/v1/thermo.proto", "acme/device/v1/device.proto"];
const STREAM: &[&str] = &["acme/stream/v1/stream.proto"];

fn golden(case: &str, file: &str) -> String {
    let p = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases").join(case).join("golden").join(file);
    fs::read_to_string(&p).unwrap_or_else(|e| panic!("{}: {e}", p.display()))
}

/// Checks the Kotlin file of every service of a case against the members of its role.
fn check(case: &str, protos: &[&str], word: &str, role: Role) {
    let lock = if case.starts_with("kotlin_acme") { ",lock={dir}/link.lock" } else { "" };
    let params = format!("target=kotlin,config={{dir}}/link.yaml{lock},api=service,role={word}");
    let m = model(&request_of(case, protos, &params)).unwrap();
    for s in &m.services {
        let (text, ms) = (golden(case, &path(s)), members(s, role));
        for i in &s.items {
            let u = i.name.to_uppercase();
            let mut want = vec![format!("{u}_ID: Int = {}", i.id), format!("{u}_CHANNEL: Int = {}", i.channel)];
            if i.kind != "topic" {
                want.push(format!("{u}_DEADLINE_MS: Int = {}", i.deadline_ms));
            }
            let sides: Vec<_> = ms.members.iter().filter(|x| x.id == i.id).collect();
            let name = link_gen::model::kotlin::member(i);
            want.push(format!("public val {name}: {}<", port(&sides)));
            for w in want {
                assert!(text.contains(&w), "{case} {}: no \"{w}\"", s.full_name);
            }
            assert_eq!(text.matches(&format!("public val {name}: ")).count(), 2, "{case}: one Method or Topic and one port for {name}");
        }
        let service_has = |p: &str| text.contains(&format!("dev.tpp.link.ports.{p}"));
        for x in &ms.members {
            assert!(service_has(&port(&[x])) || service_has(&port(&[x, x])), "{case}: {} is not imported", x.port());
        }
    }
}

#[test]
fn the_acme_files_say_what_the_members_say_for_each_role() {
    for (case, word, role) in
        [("kotlin_acme", "both", Role::Both), ("kotlin_acme_device", "device", Role::Device), ("kotlin_acme_host", "host", Role::Host)]
    {
        check(case, ACME, word, role);
    }
}

#[test]
fn the_stream_files_say_what_the_members_say_for_each_role() {
    for (case, word, role) in [
        ("kotlin_stream", "both", Role::Both),
        ("kotlin_stream_device", "device", Role::Device),
        ("kotlin_stream_host", "host", Role::Host),
    ] {
        check(case, STREAM, word, role);
    }
}

#[test]
fn each_side_has_only_its_own_port_types() {
    let (dev, host) = (
        golden("kotlin_stream_device", "acme/stream/v1/link/PumpLink.kt"),
        golden("kotlin_stream_host", "acme/stream/v1/link/PumpLink.kt"),
    );
    for shape in ["Unary", "ClientStream", "ServerStream", "BidiStream"] {
        assert!(dev.contains(&format!("{shape}Callee<")) && !dev.contains(&format!("{shape}Caller<")), "device {shape}");
        assert!(host.contains(&format!("{shape}Caller<")) && !host.contains(&format!("{shape}Callee<")), "host {shape}");
        assert!(!dev.contains(&format!("{shape}Port")) && !host.contains(&format!("{shape}Port")));
    }
    assert!(!dev.contains("import kotlin.time"), "the device calls nothing, so it imports no Duration");
}

#[test]
fn every_import_is_used_and_the_order_is_the_one_of_ktlint() {
    for case in [
        "kotlin_acked",
        "kotlin_acme",
        "kotlin_acme_device",
        "kotlin_acme_host",
        "kotlin_stream",
        "kotlin_stream_device",
        "kotlin_stream_host",
    ] {
        let base = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases").join(case).join("golden");
        let mut stack = vec![base];
        while let Some(d) = stack.pop() {
            for e in fs::read_dir(d).unwrap().flatten() {
                let p = e.path();
                if p.is_dir() {
                    stack.push(p);
                } else if p.extension().is_some_and(|x| x == "kt") {
                    let text = fs::read_to_string(&p).unwrap();
                    let imports: Vec<&str> = text.lines().filter_map(|l| l.strip_prefix("import ")).collect();
                    let rest: String = text.lines().filter(|l| !l.starts_with("import ")).collect::<Vec<_>>().join("\n");
                    for i in &imports {
                        assert!(rest.contains(i.rsplit('.').next().unwrap()), "{}: {i} is not used", p.display());
                    }
                    let key = |i: &&str| (i.starts_with("kotlin."), i.to_string());
                    let mut sorted = imports.clone();
                    sorted.sort_by_key(key);
                    assert_eq!(imports, sorted, "{}: the imports are not in order", p.display());
                }
            }
        }
    }
}
