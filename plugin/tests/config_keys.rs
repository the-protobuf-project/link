//! The keys of link.yaml for several services (generator.md 2.4: services[].file_stem, table, removed_services) and the
//! parameter api (2.3): what is read, and the error of each wrong value.

use link_gen::opts::{Api, DEFAULT_API};
use link_gen::{config, opts};

fn err(yaml: &str) -> String {
    config::parse(&format!("version: v1\n{yaml}")).unwrap_err()
}

#[test]
fn api_is_flat_or_service_and_service_is_the_default() {
    assert_eq!(DEFAULT_API, Api::Service);
    assert_eq!(opts::parse("target=c").unwrap().api, DEFAULT_API);
    assert_eq!(opts::parse("target=c,api=service").unwrap().api, Api::Service);
    assert_eq!(opts::parse("target=c,api=flat").unwrap().api, Api::Flat);
    assert_eq!(opts::parse("target=c,api=both").unwrap_err(), "api must be flat or service, found \"both\"");
}

#[test]
fn file_stem_table_and_removed_services_are_read() {
    let c = config::parse(
        "version: v1\nservices:\n  - match: a.b.S\n    file_stem: acme/thermo\ntable:\n  name: acme_link\n  c_prefix: acme_t\n  cpp_namespace: acme::t\n  \
         kotlin_package: acme.t\n  kotlin_name: AcmeT\nremoved_services:\n  - a.legacy.Old\n  - a.legacy.Older\n",
    )
    .unwrap();
    assert_eq!(c.service("a.b.S").unwrap().file_stem.as_deref(), Some("acme/thermo"));
    let t = &c.table;
    assert_eq!(t.name.as_deref(), Some("acme_link"));
    assert_eq!((t.c_prefix.as_deref(), t.cpp_namespace.as_deref()), (Some("acme_t"), Some("acme::t")));
    assert_eq!((t.kotlin_package.as_deref(), t.kotlin_name.as_deref()), (Some("acme.t"), Some("AcmeT")));
    let names: Vec<_> = c.removed.iter().map(|r| (r.line, r.name.as_str())).collect();
    assert_eq!(names, [(12, "a.legacy.Old"), (13, "a.legacy.Older")]);
    let none = config::parse("version: v1\n").unwrap();
    assert!(none.table.name.is_none() && none.removed.is_empty(), "absent keys read as the defaults");
}

#[test]
fn a_wrong_file_stem_names_the_line() {
    for bad in ["", "/abs/x", "a/../x", "a//x", "a/x.proto", "a/x.link.h", "a/", "a\\\\x"] {
        let e = err(&format!("services:\n  - match: a.S\n    file_stem: \"{bad}\"\n"));
        assert!(e.starts_with("link.yaml line 4: file_stem must be a relative path without an extension"), "{bad}: {e}");
    }
}

#[test]
fn a_wrong_table_key_names_the_line() {
    assert_eq!(err("table:\n  nme: x\n"), "link.yaml line 3: unknown key \"nme\" in table");
    assert_eq!(err("table: acme\n"), "link.yaml line 2: table must be a map");
    assert!(err("table:\n  name: Acme\n").starts_with("link.yaml line 3: table.name must be a snake_case identifier"));
    assert!(err("table:\n  name: 1x\n").contains("table.name must be a snake_case identifier"));
    assert_eq!(err("table:\n  c_prefix: a-b\n"), "link.yaml line 3: table.c_prefix must be an identifier, found \"a-b\"");
    assert_eq!(
        err("table:\n  cpp_namespace: a:b\n"),
        "link.yaml line 3: table.cpp_namespace must be a C++ namespace (identifiers separated by ::), found \"a:b\""
    );
    assert_eq!(
        err("table:\n  kotlin_package: a..b\n"),
        "link.yaml line 3: table.kotlin_package must be a package name (identifiers separated by dots), found \"a..b\""
    );
    assert_eq!(err("table:\n  kotlin_name: a.B\n"), "link.yaml line 3: table.kotlin_name must be an identifier, found \"a.B\"");
}

#[test]
fn a_wrong_removed_services_names_the_line() {
    assert_eq!(err("removed_services: a.S\n"), "link.yaml line 2: removed_services must be a list of service full names");
    assert!(err("removed_services:\n  - a.S\n  - a b\n").starts_with("link.yaml line 4: removed_services must hold service full names"));
    assert_eq!(err("removed_services:\n  - a.S\n  - a.S\n"), "link.yaml line 4: removed_services names a.S twice");
    assert!(err("removed_services:\n  - \"\"\n").contains("found \"\""));
}
