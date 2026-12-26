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
    assert!(opts::parse("target=go").unwrap_err().contains("unknown target"));
}
