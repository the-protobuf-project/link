//! Input that is not a CodeGeneratorRequest is an error on stderr with exit code 1, never an answer.

use link_gen::generate::generate;
use link_gen::wire::{put_bytes, put_uint};
use std::io::Write;
use std::process::{Command, Stdio};

/// A valid request: one file with no service, parameter target=c.
fn valid() -> Vec<u8> {
    let mut file = vec![];
    put_bytes(&mut file, 1, b"a.proto");
    put_bytes(&mut file, 2, b"p");
    let mut r = vec![];
    put_bytes(&mut r, 1, b"a.proto");
    put_bytes(&mut r, 2, b"target=c");
    put_bytes(&mut r, 15, &file);
    r
}

fn rejected(input: &[u8]) -> String {
    generate(input).expect_err(&format!("{input:02x?} was answered"))
}

/// xorshift64 with a fixed seed: the same bytes on every run.
fn random(seed: &mut u64, len: usize) -> Vec<u8> {
    (0..len)
        .map(|_| {
            *seed ^= *seed << 13;
            *seed ^= *seed >> 7;
            *seed ^= *seed << 17;
            (*seed >> 24) as u8
        })
        .collect()
}

fn run_binary(input: &[u8]) -> (Option<i32>, Vec<u8>, String) {
    let mut c = Command::new(env!("CARGO_BIN_EXE_protoc-gen-link"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    c.stdin.take().unwrap().write_all(input).unwrap();
    let o = c.wait_with_output().unwrap();
    (o.status.code(), o.stdout, String::from_utf8_lossy(&o.stderr).into_owned())
}

#[test]
fn the_valid_request_is_answered() {
    let out = generate(&valid()).expect("answered");
    assert!(!out.is_empty());
}

#[test]
fn random_bytes_are_rejected() {
    let mut seed = 0x9e37_79b9_7f4a_7c15u64;
    for len in (1..200).chain([1000, 4096]) {
        let input = random(&mut seed, len);
        assert!(rejected(&input).contains("not a CodeGeneratorRequest"), "len {len}");
    }
}

#[test]
fn every_truncation_of_a_valid_request_is_rejected() {
    let full = valid();
    for n in 0..full.len() {
        rejected(&full[..n]);
    }
}

#[test]
fn an_empty_input_is_rejected() {
    assert!(rejected(&[]).contains("the input is empty"));
}

#[test]
fn a_request_without_files_is_rejected() {
    let mut r = vec![];
    put_bytes(&mut r, 2, b"target=c");
    assert!(rejected(&r).contains("file_to_generate is empty"));
    let mut r = vec![];
    put_bytes(&mut r, 1, b"b.proto");
    assert!(rejected(&r).contains("file_to_generate b.proto is not among the proto_file entries"));
}

#[test]
fn a_known_field_of_the_wrong_kind_is_rejected() {
    let mut r = valid();
    put_uint(&mut r, 2, 7); // parameter as a varint
    assert!(rejected(&r).contains("length-delimited value was expected"));
}

#[test]
fn the_binary_writes_stderr_and_exits_with_1() {
    for input in [vec![], random(&mut 42, 64), valid()[..10].to_vec()] {
        let (code, stdout, stderr) = run_binary(&input);
        assert_eq!(code, Some(1));
        assert!(stdout.is_empty(), "nothing on stdout");
        assert!(stderr.starts_with("protoc-gen-link: invalid request: not a CodeGeneratorRequest"), "{stderr}");
    }
    let (code, stdout, _) = run_binary(&valid());
    assert_eq!((code, stdout.is_empty()), (Some(0), false));
}
