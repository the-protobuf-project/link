//! The wire reader rejects what it cannot read: bounds, varints, field numbers, wire types, groups, strings.

use link_gen::wire::{self, MAX_GROUP_DEPTH, Val, fields};

/// Reads every field of buf; returns the numbers and values (as integers or lengths) and the recorded fault.
fn read(buf: &[u8]) -> (Vec<(u32, u64)>, Option<String>) {
    wire::clear_error();
    let got = fields(buf).map(|(n, v)| (n, if let Val::Bytes(b) = v { b.len() as u64 } else { v.u() })).collect();
    (got, wire::take_error())
}

fn rejects(buf: &[u8], needle: &str) {
    let (_, e) = read(buf);
    let e = e.unwrap_or_else(|| panic!("{buf:02x?} was accepted"));
    assert!(e.contains(needle), "{e:?} does not contain {needle:?}");
}

fn group(n: usize) -> Vec<u8> {
    let mut v = vec![0x0b; n]; // start group, field 1
    v.extend(vec![0x0c; n]); // end group, field 1
    v
}

#[test]
fn well_formed_input_reads_in_order() {
    let mut b = vec![0x08, 0x96, 0x01, 0x15, 1, 0, 0, 0, 0x19, 2, 0, 0, 0, 0, 0, 0, 0, 0x22, 2, b'h', b'i'];
    b.extend([0xf8, 0xff, 0xff, 0xff, 0x0f, 0x01]); // field 536870911, varint 1
    let (got, e) = read(&b);
    assert_eq!((got, e), (vec![(1, 150), (2, 1), (3, 2), (4, 2), (536_870_911, 1)], None));
    assert_eq!(fields(&[0x08, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x01]).next().unwrap().1.u(), u64::MAX);
}

#[test]
fn a_length_beyond_the_input_is_rejected() {
    rejects(&[0x0a, 0x05, b'a', b'b'], "runs past the end");
    rejects(&[0x0a, 0x01], "runs past the end");
    rejects(&[0x0a], "truncated varint");
    rejects(&[0x0a, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x01], "runs past the end");
    let (got, _) = read(&[0x0a, 0x00]);
    assert_eq!(got, [(1, 0)], "an empty value is fine");
}

#[test]
fn fixed_values_must_be_complete() {
    rejects(&[0x15, 1, 2, 3], "runs past the end");
    rejects(&[0x19, 1, 2, 3, 4, 5, 6, 7], "runs past the end");
}

#[test]
fn a_varint_longer_than_ten_bytes_is_rejected() {
    let mut b = vec![0x08];
    b.extend([0x80; 10]);
    b.push(0x00);
    rejects(&b, "longer than 10 bytes");
    rejects(&[0x08, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x02], "wider than 64 bits");
    rejects(&[0x08, 0x80, 0x80], "truncated varint");
    rejects(&[0x88, 0x88, 0x88], "truncated varint");
}

#[test]
fn field_numbers_and_wire_types_are_checked() {
    rejects(&[0x00, 0x01], "field number 0");
    rejects(&[0x0e, 0x01], "wire type 6");
    rejects(&[0x0f], "wire type 7");
    rejects(&[0xf8, 0xff, 0xff, 0xff, 0x7f, 0x01], "too large");
    rejects(&[0x0c], "without a start");
}

#[test]
fn groups_are_skipped_when_balanced_and_rejected_when_not() {
    let mut b = group(3);
    b.extend([0x10, 0x07]);
    assert_eq!(read(&b), (vec![(2, 7)], None), "a nested group is an unknown field and is skipped");
    assert_eq!(read(&group(MAX_GROUP_DEPTH)).1, None);
    rejects(&group(MAX_GROUP_DEPTH + 1), "nests deeper");
    rejects(&[0x0b, 0x10, 0x01], "is not closed");
    rejects(&[0x0b, 0x14], "end of group 2 inside group 1");
    rejects(&[0x0b, 0x0a, 0x09], "runs past the end");
}

#[test]
fn a_fault_ends_the_iteration_and_is_kept() {
    let (got, e) = read(&[0x08, 0x01, 0x10, 0x02, 0x0a, 0x09, b'x']);
    assert_eq!(got, [(1, 1), (2, 2)]);
    assert!(e.unwrap().contains("at byte 6"));
    assert_eq!(wire::take_error(), None, "taking clears it");
}

#[test]
fn values_of_the_wrong_kind_and_bad_text_are_faults() {
    wire::clear_error();
    let (_, v) = fields(&[0x08, 0x01]).next().unwrap();
    assert_eq!(v.b(), &[] as &[u8]);
    assert!(wire::take_error().unwrap().contains("length-delimited value was expected"));
    let (_, v) = fields(&[0x0a, 0x01, b'x']).next().unwrap();
    assert_eq!(v.u(), 0);
    assert!(wire::take_error().unwrap().contains("number was expected"));
    let (_, v) = fields(&[0x0a, 0x02, 0xc3, 0x28]).next().unwrap();
    assert_eq!(v.s().chars().count(), 2);
    assert!(wire::take_error().unwrap().contains("UTF-8"));
}

#[test]
fn packed_varints_reject_a_truncated_run() {
    wire::clear_error();
    assert_eq!(wire::packed_varints(&[0x01, 0x96, 0x01]), [1, 150]);
    assert_eq!(wire::take_error(), None);
    assert_eq!(wire::packed_varints(&[0x01, 0x96]), [1]);
    assert!(wire::take_error().unwrap().contains("truncated varint"));
}
