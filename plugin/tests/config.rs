//! link.yaml, globs and parameters.

use link_gen::{config, glob, opts, yaml};

#[test]
fn glob_rules() {
    assert!(glob::matches("a.b.C.*", "a.b.C.Debug"));
    assert!(!glob::matches("a.*", "a.b.C"), "* does not cross a dot");
    assert!(glob::matches("a.**", "a.b.C"));
    assert!(glob::matches("a.b.C.Debug*", "a.b.C.DebugX"));
    assert!(glob::matches("a.b.C.?", "a.b.C.x") && !glob::matches("a.b.C.?", "a.b.C.xy"));
}

#[test]
fn yaml_reads_blocks_and_flows_with_lines() {
    let n = yaml::parse("# c\nversion: v1\nm: {a: 1, b: \"x y\"}\nl:\n  - k: 1\n    j: [1, 2]\n  - z\n").unwrap();
    assert_eq!(n.get("version").unwrap().str(), Some("v1"));
    assert_eq!(n.get("m").unwrap().get("b").unwrap().str(), Some("x y"));
    let yaml::V::List(l) = &n.get("l").unwrap().v else { panic!() };
    assert_eq!((l.len(), l[0].line, l[1].str()), (2, 5, Some("z")));
}

#[test]
fn config_is_strict_and_names_the_line() {
    let e = config::parse("version: v1\nmethods:\n  - match: a.b\n    chanel: 3\n").unwrap_err();
    assert_eq!(e, "link.yaml line 4: unknown key \"chanel\" in methods[0]");
    assert!(config::parse("version: v2\n").is_err());
    assert!(config::parse("version: v1\ncodec: flatbuffers\n").unwrap_err().contains("only protobuf"));
    let c = config::parse("version: v1\nmax_message: 256\nmethods:\n  - match: a.**\n    kind: skip\n  - match: a.b\n").unwrap();
    assert_eq!((c.max_message, c.method("a.b.C.d"), c.method("x")), (256, Some(0), None), "first match wins");
}

#[test]
fn parameters() {
    let o = opts::parse("target=c,cpp,contract,config=conf/link.yaml,role=device,c_include=a.proto=x/a.h").unwrap();
    assert_eq!(o.targets, ["c", "cpp", "contract"]);
    assert_eq!(o.lock.as_deref(), Some("conf/link.lock"));
    assert_eq!(o.c_include, [("a.proto".to_string(), "x/a.h".to_string())]);
    assert!(opts::parse("target=c,bogus=1").unwrap_err().contains("unknown parameter \"bogus\""));
    assert!(opts::parse("config=x").unwrap_err().contains("target is required"));
    let p = opts::parse("target=c+cpp;contract,facts=f.json,lock_mode=check").unwrap();
    assert_eq!((p.targets, p.facts.as_deref()), (vec!["c".into(), "cpp".into(), "contract".into()], Some("f.json")));
    assert!(opts::parse("target=java").unwrap_err().contains("unknown target"));
    assert!(opts::parse("target=go,api=flat").unwrap_err().contains("only the service API"));
}

#[test]
fn kotlin_keys_of_a_service_rule() {
    let c =
        config::parse("version: v1\nservices:\n  - match: a.b.S\n    kotlin_package: acme.valves\n    kotlin_name: ValveTable\n").unwrap();
    let r = c.service("a.b.S").unwrap();
    assert_eq!((r.kotlin_package.as_deref(), r.kotlin_name.as_deref()), (Some("acme.valves"), Some("ValveTable")));
    let e = config::parse("version: v1\nservices:\n  - match: a.b.S\n    kotlin_package: acme..valves\n").unwrap_err();
    assert_eq!(e, "link.yaml line 4: kotlin_package must be a package name (identifiers separated by dots), found \"acme..valves\"");
    let e = config::parse("version: v1\nservices:\n  - match: a.b.S\n    kotlin_name: a.B\n").unwrap_err();
    assert_eq!(e, "link.yaml line 4: kotlin_name must be an identifier, found \"a.B\"");
    assert!(
        config::parse("version: v1\nservices:\n  - match: a.b.S\n    kotlin_pkg: x\n").unwrap_err().contains("unknown key \"kotlin_pkg\"")
    );
}

#[test]
fn kotlin_is_a_target() {
    assert_eq!(opts::parse("target=c+kotlin+contract").unwrap().targets, ["c", "kotlin", "contract"]);
    assert_eq!(opts::parse("target=kotlin,config=x.yaml").unwrap().targets, ["kotlin"]);
    assert_eq!(opts::parse("target=c+nanopb").unwrap().targets, ["c", "nanopb"]);
    assert_eq!(opts::parse("target=java").unwrap_err(), "unknown target \"java\" (c, cpp, contract, kotlin, go, rust, swift, nanopb)");
    assert!(opts::parse("config=x").unwrap_err().contains("(c, cpp, contract, kotlin, go, rust, swift, nanopb)"));
    assert_eq!(opts::parse("target=go+rust").unwrap().targets, ["go", "rust"]);
    assert!(opts::parse("target=rust,api=flat").unwrap_err().contains("target rust has only the service API"));
}
