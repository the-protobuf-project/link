//! End to end: the generated C and C++ of the thermometer compile with the host clang against a snapshot of the runtime,
//! and a program per language sends a reading and makes a call over an in-memory pair of two links.
//! nanopb is not installed: tests/e2e/include holds a hand-written stand-in for the generated nanopb header.

use std::path::{Path, PathBuf};
use std::{env, fs};

mod support;
use support::{Scratch, runtime_snapshot, s, sh};

fn objects(snap: &Path, work: &Path) -> Vec<String> {
    let src = snap.join("src");
    let mut srcs: Vec<PathBuf> = vec![];
    for d in ["tpp/link/core", "tpp/link/frame"] {
        for e in fs::read_dir(src.join(d)).unwrap().flatten() {
            if e.path().extension().is_some_and(|x| x == "c") {
                srcs.push(e.path())
            }
        }
    }
    srcs.sort();
    let mut objs = vec![];
    for (i, c) in srcs.iter().enumerate() {
        let o = work.join(format!("core{i}.o"));
        let mut a = s(&["-c", "-O0", "-DTPP_LINK_COUNTERS=1", "-I"]);
        a.extend([src.display().to_string(), c.display().to_string(), "-o".into(), o.display().to_string()]);
        sh(work, "clang", &a);
        objs.push(o.display().to_string());
    }
    objs
}

#[test]
fn generated_c_and_cpp_run_against_the_runtime() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let work = env::temp_dir().join(format!("link-e2e-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(&work).unwrap();
    let _guard = Scratch(work.clone());
    let out_dir = work.join("gen");
    fs::create_dir_all(&out_dir).unwrap();
    let Some(snap) = runtime_snapshot("e2e", &work) else { return };

    let case = manifest.join("tests/cases/thermometer");
    let plugin = format!("--plugin=protoc-gen-link={}", env!("CARGO_BIN_EXE_protoc-gen-link"));
    let protoc = env::var("PROTOC").unwrap_or("/opt/homebrew/bin/protoc".into());
    sh(
        &case,
        &protoc,
        &[
            plugin,
            "-I".into(),
            "proto".into(),
            "-I".into(),
            manifest.join("tests/common").display().to_string(),
            format!("--link_out={}", out_dir.display()),
            "--link_opt=target=c,cpp,config=link.yaml,api=flat".into(),
            "acme/thermo/v1/thermo.proto".into(),
        ],
    );

    let objs = objects(&snap, &work);
    let e2e = manifest.join("tests/e2e");
    let inc = |v: &mut Vec<String>| {
        for i in [snap.join("src"), out_dir.clone(), e2e.join("include"), e2e.clone()] {
            v.extend(["-I".to_string(), i.display().to_string()]);
        }
    };
    let (cexe, cppexe) = (work.join("c_main").display().to_string(), work.join("cpp_main").display().to_string());
    let mut a = s(&["-std=c11", "-Wall", "-Wextra", "-Wpedantic", "-Werror", "-DTPP_LINK_COUNTERS=1"]);
    inc(&mut a);
    a.extend([e2e.join("c_main.c").display().to_string(), out_dir.join("acme/thermo/v1/thermo.link.c").display().to_string()]);
    a.extend(objs.clone());
    a.extend(["-o".into(), cexe.clone()]);
    sh(&work, "clang", &a);
    let out = sh(&work, &cexe, &[]);
    assert!(out.contains("e2e c ok"), "{out}");
    println!("{out}");

    let mut a = s(&["-std=c++20", "-Wall", "-Wextra", "-Wpedantic", "-Werror", "-fno-exceptions", "-fno-rtti", "-DTPP_LINK_COUNTERS=1"]);
    inc(&mut a);
    a.push(e2e.join("cpp_main.cc").display().to_string());
    a.extend(objs);
    a.extend(["-o".into(), cppexe.clone()]);
    sh(&work, "clang++", &a);
    let out = sh(&work, &cppexe, &[]);
    assert!(out.contains("e2e cpp ok"), "{out}");
    println!("{out}");
}
