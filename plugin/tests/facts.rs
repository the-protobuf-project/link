//! kiln facts: the JSON reader, the facts reader, and what they change in the model.

use link_gen::facts::{self, MethodFacts};
use link_gen::json::{self, Json};
use link_gen::wire::put_bytes;

fn doc(method: &str, facts: &str) -> String {
    format!(r#"{{"version": "kiln.facts.v1", "nodes": [{{"kind": "method", "name": "p.S.{method}", "facts": {{{facts}}}}}]}}"#)
}

#[test]
fn json_reads_what_kiln_prints() {
    let v = json::parse(r#"{"a": [1, -2.5e3, "x\n\u00e9\ud83d\ude00", true, null], "b": {}}"#).unwrap();
    let a = v.get("a").unwrap().items();
    assert_eq!(a[1], Json::Num("-2.5e3".into()));
    assert_eq!(a[2].as_str(), Some("x\n\u{e9}\u{1f600}"));
    assert_eq!((a[3].as_bool(), &a[4]), (Some(true), &Json::Null));
    assert_eq!(v.get("b"), Some(&Json::Obj(vec![])));
}

#[test]
fn json_rejects_bad_text() {
    for bad in ["", "{", "[1,]", r#"{"a" 1}"#, r#""\q""#, "tru", "{} x", "\"a\nb\"", r#""\ud800""#] {
        assert!(json::parse(bad).is_err(), "{bad:?}");
    }
    assert!(json::parse(&"[".repeat(100)).unwrap_err().contains("too deep"));
}

#[test]
fn facts_carry_class_resource_and_the_rest() {
    let f = facts::parse(&doc(
        "Get",
        r#""aip.method_class": {"value": "get"}, "aip.idempotent": {"value": true}, "aip.read_only": {"value": true},
           "aip.resource": {"value": {"kind": "resource", "name": "x.v1/Book", "file": "b.proto"}}, "aip.summary": {"value": "Gets."}"#,
    ))
    .unwrap();
    let want = MethodFacts {
        class: Some("get".into()),
        idempotent: Some(true),
        read_only: Some(true),
        resource: Some(Some("x.v1/Book".into())),
        summary: Some("Gets.".into()),
    };
    assert_eq!(f.methods["p.S.Get"], want);
    let none = facts::parse(&doc("Get", r#""aip.resource": {"value": null}"#)).unwrap();
    assert_eq!(none.methods["p.S.Get"].resource, Some(None), "a null resource is known, not missing");
    assert_eq!(none.methods["p.S.Get"].class, None);
}

#[test]
fn another_format_is_refused() {
    assert!(facts::parse(r#"{"version": "kiln.facts.v2", "nodes": []}"#).unwrap_err().contains("kiln.facts.v1"));
    assert!(facts::parse("[]").is_err());
    assert!(facts::parse("not json").unwrap_err().starts_with("facts: "));
}

#[test]
fn a_context_carries_the_facts() {
    let mut c = vec![];
    put_bytes(&mut c, 4, b"kiln.facts.v1");
    put_bytes(&mut c, 5, doc("Get", r#""aip.method_class": {"value": "get"}"#).as_bytes());
    let f = facts::from_context(&c).unwrap();
    assert_eq!(f.methods["p.S.Get"].class.as_deref(), Some("get"));
    let mut old = vec![];
    put_bytes(&mut old, 4, b"kiln.facts.v0");
    assert!(facts::from_context(&old).unwrap_err().contains("not kiln.facts.v1"));
    let mut empty = vec![];
    put_bytes(&mut empty, 4, b"kiln.facts.v1");
    assert!(facts::from_context(&empty).unwrap_err().contains("no facts"));
}
