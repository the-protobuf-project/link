//! The editions the plugin claims: every response says so, an error too, because without the claim protoc replaces the
//! error with "has not been updated to support editions".

use link_gen::generate::{MAXIMUM_EDITION, MINIMUM_EDITION, generate};
use link_gen::wire::{fields, put_bytes};

/// A request for one file with no service and the given parameter.
fn request(parameter: &[u8]) -> Vec<u8> {
    let mut file = vec![];
    put_bytes(&mut file, 1, b"a.proto");
    put_bytes(&mut file, 2, b"p");
    let mut r = vec![];
    put_bytes(&mut r, 1, b"a.proto");
    put_bytes(&mut r, 2, parameter);
    put_bytes(&mut r, 15, &file);
    r
}

/// (error, supported_features, minimum_edition, maximum_edition) of a response.
fn claim(response: &[u8]) -> (Option<String>, u64, u64, u64) {
    let (mut e, mut f, mut lo, mut hi) = (None, 0, 0, 0);
    for (n, v) in fields(response) {
        match n {
            1 => e = Some(v.s()),
            2 => f = v.u(),
            3 => lo = v.u(),
            4 => hi = v.u(),
            _ => {}
        }
    }
    (e, f, lo, hi)
}

#[test]
fn an_answer_claims_proto3_optional_and_editions_from_proto2_to_2024() {
    let (e, features, lo, hi) = claim(&generate(&request(b"target=c")).unwrap());
    assert_eq!(e, None);
    // FEATURE_PROTO3_OPTIONAL (1) and FEATURE_SUPPORTS_EDITIONS (2); EDITION_PROTO2 is 998, EDITION_2024 is 1001.
    assert_eq!((features, lo, hi), (3, 998, 1001));
    assert_eq!((lo, hi), (MINIMUM_EDITION, MAXIMUM_EDITION));
}

#[test]
fn an_error_answer_claims_them_too() {
    let (e, features, lo, hi) = claim(&generate(&request(b"nonsense")).unwrap());
    assert!(e.is_some_and(|e| e.contains("has no value")));
    assert_eq!((features, lo, hi), (3, 998, 1001));
}
