//! The Rust spellings (generator.md 12.16): prost-build's names, the shape of a module path, and the keys of link.yaml of the rust target.

use link_gen::config;
use link_gen::names_rust::{constant, field_name, is_module_path, is_type_name, snake, type_name, upper_camel, well_known};

#[test]
fn names_are_written_as_prost_build_writes_them() {
    assert_eq!(snake("PublishReading"), "publish_reading");
    assert_eq!(snake("HTTPGet"), "http_get");
    assert_eq!(snake("getFoo"), "get_foo");
    assert_eq!(snake("Foo2Bar"), "foo2_bar");
    assert_eq!(snake("v1"), "v1");
    assert_eq!(upper_camel("publish_reading"), "PublishReading");
    assert_eq!(upper_camel("HTTPGet"), "HttpGet");
    assert_eq!(constant("PublishReading"), "PUBLISH_READING");
    assert_eq!(field_name("Type"), "r#type");
    assert_eq!(field_name("Loop"), "r#loop");
    assert_eq!(field_name("Self"), "self_");
    assert_eq!(field_name("Super"), "super_");
    assert_eq!(field_name("Match"), "r#match");
    assert_eq!(field_name("Reading"), "reading");
    assert_eq!(type_name("self"), "Self_");
    assert_eq!(type_name("get_foo"), "GetFoo");
    assert_eq!(field_name("__"), "");
}

#[test]
fn a_module_path_has_identifiers_and_a_known_start() {
    for ok in ["crate", "crate::pb", "my_protos", "::my_protos::generated", "super::pb", "self::a", "super::super::x", "a::r#type"] {
        assert!(is_module_path(ok), "{ok}");
    }
    for bad in ["", "::", "a::", "a::::b", "a-b", "1a", "a::type", "a::crate", "::crate", "a b", "crate::self"] {
        assert!(!is_module_path(bad), "{bad}");
    }
    assert!(is_type_name("Meter") && is_type_name("Meter2") && !is_type_name("meter") && !is_type_name("Self") && !is_type_name("A_b"));
}

#[test]
fn the_well_known_types_are_those_of_prost_build() {
    assert_eq!(well_known("Duration").unwrap(), "::prost_types::Duration");
    assert_eq!(well_known("Empty").unwrap(), "()");
    assert_eq!(well_known("StringValue").unwrap(), "String");
    assert_eq!(well_known("FieldMask").unwrap(), "::prost_types::FieldMask");
}

fn err(yaml: &str) -> String {
    config::parse(&format!("version: v1\n{yaml}")).unwrap_err()
}

#[test]
fn the_keys_of_the_rust_target_are_checked() {
    let ok = config::parse("version: v1\nservices:\n  - match: \"a.B\"\n    rust_dir: a/b\n    rust_name: Meter\ntable:\n  rust_dir: gen\nrust_crate: crate::pb\nrust_paths:\n  a.b: crate::x\n").unwrap();
    assert_eq!(ok.services[0].rust_dir.as_deref(), Some("a/b"));
    assert_eq!(ok.services[0].rust_name.as_deref(), Some("Meter"));
    assert_eq!(ok.table.rust_dir.as_deref(), Some("gen"));
    assert_eq!(ok.rust_crate.as_deref(), Some("crate::pb"));
    assert_eq!(ok.rust_paths, [("a.b".to_string(), "crate::x".to_string(), 10)]);
    assert!(
        err("services:\n  - match: a\n    rust_name: meter\n").contains("services[].rust_name must be an upper camel case Rust identifier")
    );
    assert!(err("services:\n  - match: a\n    rust_name: Self\n").contains("services[].rust_name must be an upper camel case"));
    assert!(err("services:\n  - match: a\n    rust_dir: /abs\n").contains("services[].rust_dir must be a relative directory"));
    assert!(err("services:\n  - match: a\n    rust_dir: a/../b\n").contains("services[].rust_dir must be a relative directory"));
    assert!(err("table:\n  rust_dir: \"a b\"\n").contains("table.rust_dir must be a relative directory"));
    assert!(err("rust_crate: \"a-b\"\n").contains("rust_crate must be a Rust module path"));
    assert!(err("rust_paths:\n  a.b: \"x y\"\n").contains("rust_paths: the value for a.b must be a Rust module path"));
    assert!(err("rust_paths:\n  \"a-b\": crate::x\n").contains("rust_paths: the key a-b must be a proto package"));
    assert!(err("rust_paths: x\n").contains("rust_paths must be a map"));
}
