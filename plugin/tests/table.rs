//! The table unit (generator.md 12.13.2): its numbers are the numbers of the flat files of the same run, in C, C++ and Kotlin, and
//! they are the same for the device and the host; only kHandlersNeeded depends on the role.

use std::fs;
use std::path::PathBuf;

const CASES: &[&str] = &["starter", "updates", "bench", "starter_updates", "two_services_one_package", "two_services_two_packages"];

fn golden(case: &str, path: &str) -> String {
    let p = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases").join(case).join("golden").join(path);
    fs::read_to_string(&p).unwrap_or_else(|e| panic!("{}: {e}", p.display()))
}

/// The files of a golden directory whose name ends with the suffix, sorted.
fn find(case: &str, suffix: &str) -> Vec<String> {
    fn walk(d: &std::path::Path, base: &std::path::Path, out: &mut Vec<String>) {
        for e in fs::read_dir(d).unwrap().flatten() {
            let p = e.path();
            if p.is_dir() { walk(&p, base, out) } else { out.push(p.strip_prefix(base).unwrap().display().to_string()) }
        }
    }
    let base = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases").join(case).join("golden");
    let mut all = vec![];
    walk(&base, &base, &mut all);
    all.retain(|f| f.ends_with(suffix));
    all.sort();
    all
}

/// The value of "#define PREFIX_SUFFIX value".
fn def(text: &str, suffix: &str) -> String {
    let l = text.lines().find(|l| l.starts_with("#define ") && l.split(' ').nth(1).is_some_and(|n| n.ends_with(suffix))).unwrap();
    l.split(' ').nth(2).unwrap().to_string()
}

/// The text after "NAME =" or "NAME{" up to the end of the statement.
fn after(text: &str, name: &str) -> String {
    let l =
        text.lines().find(|l| l.contains(&format!("{name} =")) || l.contains(&format!("{name}{{"))).unwrap_or_else(|| panic!("no {name}"));
    let rest = &l[l.find(name).unwrap() + name.len()..];
    let rest = rest.trim_start_matches([' ', '=', ':']).trim_start_matches('{');
    rest.split(['}', ';']).next().unwrap().trim().to_string()
}

/// The text after "NAME: Type = " on the line of a Kotlin constant.
fn kt(text: &str, name: &str) -> String {
    let i = text.find(&format!("val {name}:")).unwrap_or_else(|| panic!("no {name}"));
    let rest = &text[i..];
    rest[rest.find("= ").unwrap() + 2..].split('\n').next().unwrap().trim().to_string()
}

#[test]
fn the_c_table_unit_has_the_numbers_of_the_service_files() {
    for case in CASES {
        let (th, tc) = (golden(case, "link.table.h"), golden(case, "link.table.c"));
        let services = find(case, ".link.h");
        assert!(!services.is_empty(), "{case}");
        for h in services {
            let (sh, sc) = (golden(case, &h), golden(case, &h.replace(".link.h", ".link.c")));
            for key in ["_N", "_CHANNELS_NEEDED", "_NAMES_DIGEST", "_SCHEMA_DIGEST"] {
                assert_eq!(def(&th, key), def(&sh, key), "{case} {h} {key}");
            }
            let digests =
                |t: &str| t[t.find("_prefix_digests[").unwrap()..].split('{').nth(1).unwrap().split('}').next().unwrap().to_string();
            assert_eq!(digests(&tc), digests(&sc), "{case} {h}: prefix digests");
        }
        assert!(def(&th, "_MAX_MESSAGE").trim_end_matches('u').parse::<u32>().unwrap() >= 1);
    }
}

#[test]
fn the_cpp_table_unit_has_the_numbers_of_the_service_files() {
    for case in CASES {
        let t = golden(case, "link.table.hpp");
        for f in find(case, ".link.hpp") {
            let s = golden(case, &f);
            for key in ["kTableSize", "kNamesDigest", "kSchemaDigest", "kPrefixDigests", "kRetired", "kChannelsNeeded"] {
                assert_eq!(after(&t, key), after(&s, key), "{case} {f} {key}");
            }
        }
    }
}

#[test]
fn the_kotlin_table_unit_has_the_numbers_of_the_c_table_unit() {
    let hexes = |t: &str| -> Vec<String> {
        t.split(|c: char| !c.is_ascii_alphanumeric()).filter(|w| w.len() == 11 && w.starts_with("0x")).map(String::from).collect()
    };
    for case in CASES {
        let (t, h, c) = (golden(case, "link/LinkTable.kt"), golden(case, "link.table.h"), golden(case, "link.table.c"));
        assert_eq!(kt(&t, "NAMES_COUNT"), def(&h, "_N").trim_end_matches('u'), "{case}: NAMES_COUNT");
        assert_eq!(kt(&t, "CHANNELS_NEEDED"), def(&h, "_CHANNELS_NEEDED").trim_end_matches('u'), "{case}: CHANNELS_NEEDED");
        assert_eq!(kt(&t, "SCHEMA_DIGEST"), def(&h, "_SCHEMA_DIGEST"), "{case}: SCHEMA_DIGEST");
        let digests = &t[t.find("val NAMES_DIGESTS").unwrap()..];
        assert_eq!(
            hexes(digests.split(')').next().unwrap()),
            hexes(c.split("_prefix_digests[").nth(1).unwrap().split('}').next().unwrap()),
            "{case}"
        );
        assert_eq!(kt(&t, "RETIRED"), "emptyList()", "{case}: no removed entry in this case");
        for f in find(case, "Link.kt") {
            assert!(!golden(case, &f).contains("NAMES_COUNT"), "{case} {f}: the numbers of the link are in the table unit only");
        }
    }
}

#[test]
fn the_table_unit_is_the_same_for_every_role_but_the_handlers() {
    let strip = |t: String| {
        t.lines().filter(|l| !l.contains("kHandlersNeeded") && !l.contains("The handlers the role needs")).collect::<Vec<_>>().join("\n")
    };
    for case in CASES {
        let both = strip(golden(case, "link.table.hpp"));
        for role in ["device", "host"] {
            let other = golden(&format!("{case}_{role}"), "link.table.hpp");
            assert_eq!(both, strip(other.clone()), "{case}: the C++ table unit of role {role} differs in more than kHandlersNeeded");
            assert!(other.contains(&format!("(role={role}: ")), "{case}: the comment of kHandlersNeeded names the role");
        }
        assert!(golden(case, "link.table.hpp").contains("(role=both: "));
    }
}
