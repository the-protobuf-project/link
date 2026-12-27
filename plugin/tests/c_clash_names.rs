//! The names of the generated C service files and the clash check (src/model/c_names.rs): every file-level function, type and macro
//! name that starts with the service prefix in the golden thermo.service.h and thermo.service.c of the starter device must be a name
//! that the check knows, so that a method named like one is refused and does not generate C that fails to compile.
//!
//! The golden text is read simply, line by line, and only at column 0 (the generator never indents a file-level declaration):
//! a `#define NAME` (the arguments of a macro dropped), a `typedef struct NAME NAME;`, a `struct NAME {`, a closing `} NAME;`, and a
//! definition or declaration, whose name is the identifier before the first `(` or before the `=` of a table.

mod support;

use link_gen::generate::model;
use link_gen::model::c_service_file_names;
use std::{collections::BTreeSet, env, fs, path::PathBuf};
use support::request_of;

/// The file-level names in the text of a generated C file or header that start with prefix (either case).
fn names_of(text: &str, prefix: &str) -> BTreeSet<String> {
    let ident = |s: &str| s.trim_end().rsplit(|c: char| !(c.is_ascii_alphanumeric() || c == '_')).next().unwrap_or("").to_string();
    let mut out = BTreeSet::new();
    for l in text.lines() {
        let name = if let Some(r) = l.strip_prefix("#define ") {
            r.split([' ', '(']).next().unwrap_or("").to_string()
        } else if let Some(r) = l.strip_prefix("} ") {
            r.trim_end_matches(';').to_string()
        } else if l.starts_with("typedef struct ") && l.ends_with(';') {
            ident(l.trim_end_matches(';'))
        } else if let Some(r) = l.strip_prefix("struct ") {
            r.split(' ').next().unwrap_or("").to_string()
        } else if l.starts_with(|c: char| c.is_ascii_alphabetic()) && !l.starts_with("typedef") {
            let head = l.split(['(', '=']).next().unwrap_or("");
            if l.contains('(') || l.contains('=') { ident(head) } else { String::new() }
        } else {
            String::new()
        };
        if name.to_ascii_lowercase().starts_with(prefix) {
            out.insert(name);
        }
    }
    out
}

#[test]
fn the_parser_reads_the_kinds_of_declaration() {
    let text = "#define A_B(x, y) \\\n    x\ntypedef struct a_b a_b;\nstatic int32_t a_b_f(a_b *s) {\nstatic const a_b_t a_b_ops = {.x = 1};\n} a_b_c;\nstruct a_b {\nint32_t a_b_g(void);\n    a_b_inner(x);\n";
    let got: Vec<String> = names_of(text, "a_b").into_iter().collect();
    assert_eq!(got, ["A_B", "a_b", "a_b_c", "a_b_f", "a_b_g", "a_b_ops"]);
}

#[test]
fn every_file_level_name_of_the_golden_starter_service_is_known_to_the_clash_check() {
    let m =
        model(&request_of("starter_device", &["acme/thermo/v1/thermo.proto"], "target=c,config={dir}/link.yaml,api=service,role=device"))
            .unwrap();
    let s = &m.services[0];
    let known: BTreeSet<String> = c_service_file_names(s).into_iter().collect();
    let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases/starter_device/golden/acme/thermo/v1");
    let prefix = s.c_prefix.to_ascii_lowercase();
    let mut missing = vec![];
    for f in ["thermo.service.h", "thermo.service.c"] {
        let found = names_of(&fs::read_to_string(dir.join(f)).unwrap(), &prefix);
        assert!(found.len() > 20, "{f}: the parser found only {} names", found.len());
        missing.extend(found.into_iter().filter(|n| !known.contains(n)).map(|n| format!("{f}: {n}")));
    }
    assert!(
        missing.is_empty(),
        "names that the generated C writes and the clash check does not know (src/model/c_names.rs):\n{}",
        missing.join("\n")
    );
}
