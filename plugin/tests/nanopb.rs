//! The .options file of the plugin against the real nanopb (generator.md section 8). The test needs LINK_NANOPB (the nanopb folder) and
//! LINK_NANOPB_PYTHON (a python3 that has protobuf); without them it prints one SKIPPED line, and LINK_NANOPB_REQUIRE=1 makes that a
//! failure. It writes only under the target directory of cargo.

use std::collections::BTreeMap;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

#[path = "nanopb/parse.rs"]
mod parse;
use parse::{bounds, protos, sizes, structs, walk_json};

/// One case: its extra protos for nanopb, the structs that may have callbacks, the C file, and the -D macros (name, message).
struct Case {
    name: &'static str,
    extra: &'static [&'static str],
    callbacks: &'static [&'static str],
    c: &'static str,
    defines: &'static [(&'static str, &'static str)],
}

const CASES: [Case; 2] = [
    Case {
        name: "nanopb_options",
        extra: &[],
        callbacks: &["acme_logbook_v1_Scratch"],
        c: "logbook_roundtrip.c",
        defines: &[("MAX_PUBLISH_ENTRY", "acme.logbook.v1.PublishEntryRequest")],
    },
    Case {
        name: "starter_nanopb",
        extra: &["google/protobuf/duration.proto"],
        callbacks: &[],
        c: "starter_roundtrip.c",
        defines: &[
            ("MAX_PUBLISH_READING", "acme.thermo.v1.PublishReadingRequest"),
            ("MAX_REPLAY_REQUEST", "acme.thermo.v1.ReplayReadingsRequest"),
        ],
    },
];

/// The nanopb folder and its python, or None after the SKIPPED line.
fn nanopb() -> Option<(PathBuf, PathBuf)> {
    let get = |v: &str| env::var_os(v).map(PathBuf::from).filter(|p| p.exists());
    if let (Some(n), Some(p)) = (get("LINK_NANOPB"), get("LINK_NANOPB_PYTHON")) {
        return Some((n, p));
    }
    let why = "nanopb SKIPPED: LINK_NANOPB (the nanopb folder) and LINK_NANOPB_PYTHON (its python3) are not both set to existing paths";
    assert!(env::var("LINK_NANOPB_REQUIRE").as_deref() != Ok("1"), "{why}");
    eprintln!("{why}; LINK_NANOPB_REQUIRE=1 makes this a failure");
    None
}

fn protoc() -> String {
    env::var("PROTOC").unwrap_or("/opt/homebrew/bin/protoc".into())
}

/// Runs a command; its output, or a panic with it when it fails.
fn run(c: &mut Command) -> String {
    let o = c.output().unwrap_or_else(|e| panic!("{c:?}: {e}"));
    let text = format!("{}{}", String::from_utf8_lossy(&o.stdout), String::from_utf8_lossy(&o.stderr));
    assert!(o.status.success(), "{c:?} failed:\n{text}");
    text
}

fn check(c: &Case, nano: &Path, python: &Path) {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let case = manifest.join("tests/cases").join(c.name);
    let tmp = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("nanopb-{}", c.name));
    let _ = fs::remove_dir_all(&tmp);
    let (opts, out) = (tmp.join("opts"), tmp.join("out"));
    fs::create_dir_all(&opts).unwrap();
    fs::create_dir_all(&out).unwrap();
    let common = manifest.join("tests/common");
    let files = protos(&case.join("proto"));
    let params = fs::read_to_string(case.join("params")).unwrap().trim().replace("target=nanopb", "target=nanopb+contract");
    run(Command::new(protoc())
        .current_dir(&case)
        .args(["-I", "proto", "-I"])
        .arg(&common)
        .args(&files)
        .arg(format!("--link_out={}", opts.display()))
        .arg(format!("--link_opt={params}"))
        .arg(format!("--plugin=protoc-gen-link={}", env!("CARGO_BIN_EXE_protoc-gen-link"))));
    let wrapper = tmp.join("protoc-gen-nanopb");
    fs::write(&wrapper, format!("#!/bin/sh\nexec '{}' '{}'\n", python.display(), nano.join("generator/protoc-gen-nanopb").display()))
        .unwrap();
    fs::set_permissions(&wrapper, fs::Permissions::from_mode(0o755)).unwrap();
    let skip = "-x buf/validate/validate.proto -x google/api/annotations.proto -x google/api/field_behavior.proto";
    run(Command::new(protoc())
        .current_dir(&case)
        .args(["-I", "proto", "-I"])
        .arg(&common)
        .args(&files)
        .args(c.extra)
        .arg(format!("--nanopb_out={}", out.display()))
        .arg(format!("--nanopb_opt=-I{} {skip}", opts.display()))
        .arg(format!("--plugin=protoc-gen-nanopb={}", wrapper.display())));
    // The headers: no callback in a struct of a message the link carries; the ones the options file does not cover have them.
    let (mut nsize, mut all) = (BTreeMap::new(), BTreeMap::new());
    let generated: Vec<String> = files.iter().cloned().chain(c.extra.iter().map(|s| s.to_string())).collect();
    for f in &generated {
        let h = fs::read_to_string(out.join(f.replace(".proto", ".pb.h"))).unwrap();
        nsize.extend(sizes(&h));
        all.extend(structs(&h));
    }
    for (name, body) in &all {
        assert_eq!(body.contains("pb_callback_t"), c.callbacks.contains(&name.as_str()), "{}: {name}: callbacks in the struct", c.name);
    }
    for want in c.callbacks {
        assert!(all.contains_key(*want), "{}: the header has no struct {want}", c.name);
    }
    let contract = walk_json(&opts);
    assert!(!contract.is_empty(), "{}: no contract written", c.name);
    let ours = bounds(&contract);
    let mut cc = Command::new(env::var("CC").unwrap_or("clang".into()));
    cc.args(["-std=c11", "-Wall", "-Wextra", "-Werror", "-I"]).arg(nano).arg("-I").arg(&out);
    for (m, msg) in c.defines {
        cc.arg(format!("-D{m}={}", ours[*msg]));
    }
    cc.arg(manifest.join("tests/nanopb").join(c.c));
    for f in &generated {
        cc.arg(out.join(f.replace(".proto", ".pb.c")));
    }
    let exe = tmp.join("roundtrip");
    run(cc.args(["pb_common.c", "pb_encode.c", "pb_decode.c"].map(|s| nano.join(s))).arg("-o").arg(&exe));
    println!("{}", run(&mut Command::new(&exe)).trim());
    println!("{}: message | nanopb TYPE_size | plugin NAME_MAX_SIZE", c.name);
    for (msg, n) in &ours {
        let size = nsize[&msg.replace('.', "_")];
        println!("  {msg:<48} {size:>5} {n:>5}");
        assert!(size >= *n, "{msg}: nanopb size {size} is smaller than the bound {n}: the options file is too small");
    }
}

#[test]
fn nanopb_makes_bounded_structs_from_the_options_file() {
    let Some((nano, python)) = nanopb() else { return };
    for c in &CASES {
        check(c, &nano, &python);
    }
}
