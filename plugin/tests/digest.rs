//! The golden values of generator.md 5.3 and 5.4, and the canonical schema text of the worked example.

use link_gen::digest::{as_u32, creation_text, entry_hash, from_hex, hex, prefix, schema};
use link_gen::sha256::sha256;

const READING: &str = "acme.thermo.v1.Thermometer.Reading";
const SET: &str = "acme.thermo.v1.Thermometer.SetInterval";
const RESET: &str = "acme.thermo.v1.Thermometer.Reset";
const EMPTY: &str = "google.protobuf.Empty";

#[test]
fn sha256_known_answers() {
    let h = |s: &[u8]| sha256(s).iter().map(|b| format!("{b:02x}")).collect::<String>();
    assert_eq!(h(b""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    assert_eq!(h(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    let long = vec![b'a'; 1000];
    assert_eq!(h(&long), "41edece42d63e8d9bf515a9ba6932e1c20cbc9f5a5d134645adb5db1b9737ea3");
}

#[test]
fn worked_example_of_5_3() {
    let rows = [
        (32, "topic", READING, "acme.thermo.v1.Reading", EMPTY, "ae41bdde", "a363e209", 0x09e263a3u32),
        (33, "call", SET, "acme.thermo.v1.SetIntervalRequest", "acme.thermo.v1.SetIntervalResponse", "c680ba55", "64eeef38", 0x38efee64),
        (34, "call", RESET, EMPTY, EMPTY, "0a8577f8", "7fbebb14", 0x14bbbe7f),
    ];
    let mut d = [0u8; 4];
    for (id, kind, name, input, output, hash, digest, u) in rows {
        let text = creation_text(id, kind, name, input, output);
        assert!(text.contains('|') && !text.contains('\\'));
        let h = entry_hash(&text);
        assert_eq!(hex(h), hash, "hash of entry {id}");
        d = prefix(d, h);
        assert_eq!(hex(d), digest, "d({}) bytes", id - 31);
        assert_eq!(as_u32(d), u, "d({}) as u32", id - 31);
    }
    assert_eq!(as_u32(entry_hash(&creation_text(32, "topic", READING, "acme.thermo.v1.Reading", EMPTY))), 0xdebd41ae);
    assert_eq!(from_hex("a363e209"), Some([0xa3, 0x63, 0xe2, 0x09]));
    assert_eq!(from_hex("A363E209"), None);
}

#[test]
fn schema_digest_of_5_4() {
    let text = "M|acme.thermo.v1.Reading\nF|1|singular|sint32|||\nF|2|singular|uint32|||\nM|acme.thermo.v1.SetIntervalRequest\n\
                F|1|singular|uint32|||\nM|acme.thermo.v1.SetIntervalResponse\nF|1|singular|uint32|||\nM|google.protobuf.Empty\n";
    let d = schema(text);
    assert_eq!(hex(d), "e5afa9bc");
    assert_eq!(as_u32(d), 0xbca9afe5);
}

#[test]
fn a_stream_kind_word_is_part_of_the_creation_text_12_2() {
    // The entry of generator.md 12.2: the History stream is entry 35, after the three entries of 5.3.
    let text =
        creation_text(35, "server_stream", "acme.thermo.v1.Thermometer.History", "acme.thermo.v1.HistoryRequest", "acme.thermo.v1.Reading");
    assert_eq!(text, "35|server_stream|acme.thermo.v1.Thermometer.History|acme.thermo.v1.HistoryRequest|acme.thermo.v1.Reading");
    let h = entry_hash(&text);
    assert_eq!(hex(h), "da2dd659");
    let d3 = from_hex("7fbebb14").unwrap();
    assert_eq!(hex(prefix(d3, h)), "e8838b2b");
    assert_eq!(as_u32(prefix(d3, h)), 0x2b8b83e8);
}
