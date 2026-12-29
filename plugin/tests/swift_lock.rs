//! The ids and digests are the same in every language: the lock of each Swift golden case is the lock of its Kotlin or Go sibling,
//! and the digests in its table unit are the digests in the table unit of the sibling.

use std::{fs, path::PathBuf};

/// Each Swift case, its sibling (same protos and link.yaml), and the table unit of the sibling.
const PAIRS: [(&str, &str, &str); 7] = [
    ("swift_stream", "kotlin_stream", "link/LinkTable.kt"),
    ("swift_starter_host", "go_starter_host", "link/link.table.go"),
    ("swift_starter_device", "go_starter_device", "link/link.table.go"),
    ("swift_topics", "go_topics", "link/link.table.go"),
    ("swift_two_services", "two_services_one_package", "link/LinkTable.kt"),
    ("swift_starter_updates_host", "kotlin_starter_updates_host", "link/LinkTable.kt"),
    ("swift_bench_host", "kotlin_bench_host", "link/LinkTable.kt"),
];

fn read(case: &str, file: &str) -> String {
    let p = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases").join(case).join("golden").join(file);
    fs::read_to_string(&p).unwrap_or_else(|e| panic!("{}: {e}", p.display()))
}

/// The 8-digit hexadecimal literals of a text, in order.
fn literals(text: &str) -> Vec<String> {
    let b = text.as_bytes();
    let hex = |c: u8| c.is_ascii_digit() || (b'a'..=b'f').contains(&c);
    (0..b.len().saturating_sub(10))
        .filter(|&i| {
            b[i] == b'0' && b[i + 1] == b'x' && b[i + 2..i + 10].iter().all(|&c| hex(c)) && !b.get(i + 10).is_some_and(|&c| hex(c))
        })
        .map(|i| text[i..i + 10].to_string())
        .collect()
}

#[test]
fn the_swift_cases_have_the_lock_of_their_siblings() {
    for (swift, sibling, _) in PAIRS {
        assert_eq!(read(swift, "link.lock"), read(sibling, "link.lock"), "{swift}: the lock differs from {sibling}");
    }
}

#[test]
fn the_swift_table_has_the_digests_of_the_table_of_the_sibling() {
    for (swift, sibling, table) in PAIRS {
        let (ours, theirs) = (literals(&read(swift, "LinkTable.swift")), literals(&read(sibling, table)));
        assert!(ours.len() >= 3, "{swift}: no digests in the table unit");
        assert_eq!(ours, theirs, "{swift}: the digests differ from {sibling}");
    }
}
