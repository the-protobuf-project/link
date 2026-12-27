//! The Go spellings (generator.md 12.15) and the keys of link.yaml that belong to the go target.

use link_gen::config;
use link_gen::names_go::{alias, go_camel, go_type_name, is_exported, is_go_keyword, package_name, split};

#[test]
fn proto_names_get_the_exported_spelling_of_protoc_gen_go() {
    assert_eq!(go_camel("publishReading"), "PublishReading");
    assert_eq!(go_camel("get_foo"), "GetFoo");
    assert_eq!(go_camel("_x"), "Xx");
    assert_eq!(go_camel("Get_Foo"), "Get_Foo");
    assert_eq!(go_type_name("Outer.Inner"), "Outer_Inner");
    assert!(is_exported("Config") && !is_exported("config") && !is_exported("Con-fig"));
    assert!(is_go_keyword("func") && is_go_keyword("type") && !is_go_keyword("link"));
}

#[test]
fn a_go_package_value_has_a_path_and_a_name() {
    assert_eq!(split("a/b;c"), ("a/b", Some("c")));
    assert_eq!(split("a/b"), ("a/b", None));
    assert_eq!(package_name("example.com/acme/thermo/v1"), "v1");
    assert_eq!(package_name("example.com/acme/thermo-x;thermo"), "thermo");
    assert_eq!(package_name("example.com/acme/thermo-x"), "thermo_x");
    assert_eq!(alias("example.com/acme/thermo/v1"), "thermov1");
    assert_eq!(alias("example.com/acme/thermo"), "thermo");
    assert_eq!(alias("example.com/acme/thermo/v1;pb"), "pb");
    assert_eq!(alias("google.golang.org/protobuf/types/known/durationpb"), "durationpb");
}

fn err(yaml: &str) -> String {
    config::parse(&format!("version: v1\n{yaml}")).unwrap_err()
}

#[test]
fn the_keys_of_the_go_target_are_checked() {
    let ok = config::parse("version: v1\nservices:\n  - match: \"a.B\"\n    go_package: a/b/link;blink\n    go_name: Meter\ntable:\n  go_package: gen/table\ngo_packages:\n  a/b.proto: example.com/x;x\n").unwrap();
    assert_eq!(ok.services[0].go_package.as_deref(), Some("a/b/link;blink"));
    assert_eq!(ok.services[0].go_name.as_deref(), Some("Meter"));
    assert_eq!(ok.table.go_package.as_deref(), Some("gen/table"));
    assert_eq!(ok.go_packages, [("a/b.proto".to_string(), "example.com/x;x".to_string(), 9)]);
    assert!(err("services:\n  - match: a\n    go_name: meter\n").contains("services[].go_name must be an exported Go identifier"));
    assert!(err("services:\n  - match: a\n    go_package: /abs\n").contains("services[].go_package must be a relative directory"));
    assert!(err("services:\n  - match: a\n    go_package: a/../b\n").contains("services[].go_package must be a relative directory"));
    assert!(err("services:\n  - match: a\n    go_package: a;func\n").contains("services[].go_package must be a relative directory"));
    assert!(err("table:\n  go_package: \"a b\"\n").contains("table.go_package must be a relative directory"));
    assert!(err("go_packages:\n  a.proto: \"x y\"\n").contains("go_packages: the value for a.proto must be a Go import path"));
    assert!(err("go_packages: x\n").contains("go_packages must be a map"));
}
