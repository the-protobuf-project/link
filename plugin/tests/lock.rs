//! Lock rules of generator.md 4.2 on the assignment function, without protoc.

use link_gen::lock::assign::{Live, assign};
use link_gen::lock::{self, Entry};

fn live(name: &str, kind: &str, input: &str, output: &str) -> Live {
    Live { name: name.into(), kind: kind.into(), input: input.into(), output: output.into(), renamed_from: None }
}

fn first() -> Vec<Entry> {
    let l = [live("p.S.B", "call", "p.X", "p.Y"), live("p.S.A", "topic", "p.X", "google.protobuf.Empty")];
    assign(&[], &l).unwrap().0
}

#[test]
fn new_entries_are_sorted_bytewise_and_numbered_from_32() {
    let e = first();
    assert_eq!((e[0].id, e[0].name.as_str()), (32, "p.S.A"));
    assert_eq!((e[1].id, e[1].name.as_str()), (33, "p.S.B"));
    assert_eq!(lock::parse(&lock::render(&e)).unwrap(), e, "render then parse is the identity");
}

#[test]
fn removal_keeps_the_line_and_a_returning_name_gets_a_new_id() {
    let e = first();
    let (e2, _) = assign(&e, &[live("p.S.A", "topic", "p.X", "google.protobuf.Empty")]).unwrap();
    assert!(e2[1].removed && !e2[0].removed && e2.len() == 2);
    assert_eq!(e2[0..1], e[0..1], "an old live entry never changes");
    let (e3, _) = assign(&e2, &[live("p.S.A", "topic", "p.X", "google.protobuf.Empty"), live("p.S.B", "call", "p.X", "p.Y")]).unwrap();
    assert_eq!((e3.len(), e3[2].id, e3[2].name.as_str(), e3[2].removed), (3, 34, "p.S.B", false));
    lock::parse(&lock::render(&e3)).unwrap();
}

#[test]
fn a_type_change_removes_the_entry_and_appends_a_new_one() {
    let e = first();
    let l = [live("p.S.A", "topic", "p.Z", "google.protobuf.Empty"), live("p.S.B", "call", "p.X", "p.Y")];
    let (e2, warn) = assign(&e, &l).unwrap();
    assert!(e2[0].removed && e2[2].id == 34 && e2[2].input == "p.Z");
    assert_eq!(warn.len(), 1);
}

#[test]
fn rename_with_renamed_from_keeps_id_hash_and_digest() {
    let e = first();
    let mut renamed = live("p.S.C", "call", "p.X", "p.Y");
    renamed.renamed_from = Some(("p.S.B".into(), 7));
    let (e2, _) = assign(&e, &[live("p.S.A", "topic", "p.X", "google.protobuf.Empty"), renamed.clone()]).unwrap();
    assert_eq!((e2[1].id, e2[1].name.as_str(), e2[1].hash, e2[1].digest), (33, "p.S.C", e[1].hash, e[1].digest));
    assert_eq!(e2[1].created_as.as_deref(), Some("33|call|p.S.B|p.X|p.Y"));
    lock::parse(&lock::render(&e2)).unwrap();
    renamed.renamed_from = Some(("p.S.Nope".into(), 7));
    let err = assign(&e, &[renamed]).unwrap_err();
    assert!(err.contains("link.yaml line 7") && err.contains("no live lock entry has this name"), "{err}");
}

#[test]
fn rename_without_renamed_from_is_a_removal_and_a_new_id() {
    let e = first();
    let (e2, _) = assign(&e, &[live("p.S.A", "topic", "p.X", "google.protobuf.Empty"), live("p.S.C", "call", "p.X", "p.Y")]).unwrap();
    assert!(e2[1].removed && e2[2].id == 34 && e2[2].created_as.is_none());
}

#[test]
fn a_hand_edited_lock_is_refused() {
    let text = lock::render(&first());
    let bad = text.replacen("id: 33", "id: 40", 1);
    assert!(lock::parse(&bad).unwrap_err().contains("id must be 33"));
    let first_hash = lock::parse(&text).unwrap()[0].hash;
    let bad = text.replacen(&link_gen::digest::hex(first_hash), "00000000", 1);
    assert!(lock::parse(&bad).unwrap_err().contains("hash 00000000 does not match the recomputed"));
    assert!(lock::parse("version: 1\nentries: []\nextra: 1\n").is_ok(), "top level keys are not checked by parse");
    assert!(lock::parse(&text.replace("kind: call", "kind: call\n    colour: red")).unwrap_err().contains("unknown key"));
}
