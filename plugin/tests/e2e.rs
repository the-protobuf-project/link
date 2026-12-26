//! End to end: the generated C and C++ of the thermometer compile with the host clang against a snapshot of the runtime,
//! and a program per language sends a reading and makes a call over an in-memory pair of two links.
//! nanopb is not installed: tests/e2e/include holds a hand-written stand-in for the generated nanopb header.

use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

/// A directory that is removed when it is dropped.
struct Scratch(PathBuf);

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn sh(cwd: &Path, prog: &str, args: &[String]) -> String {
    let o = Command::new(prog).current_dir(cwd).args(args).output().unwrap_or_else(|e| panic!("{prog}: {e}"));
    let text = format!("{}{}", String::from_utf8_lossy(&o.stdout), String::from_utf8_lossy(&o.stderr));
    assert!(o.status.success(), "{prog} {args:?} failed:\n{text}");
    text
}

fn s(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}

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
    let runtime = PathBuf::from(
        env::var("LINK_RUNTIME_CPP").unwrap_or("/Users/srikanthkandarp/Projects/personal/the-protobuf-project/embedded/runtime-cpp".into()),
    );
    if !runtime.join(".git").exists() {
        let why =
            format!("the runtime checkout {} is not a git checkout; set LINK_RUNTIME_CPP to the runtime-cpp checkout", runtime.display());
        if env::var("LINK_E2E_SKIP").is_ok_and(|v| v == "1") {
            eprintln!("e2e SKIPPED: {why}");
            return;
        }
        panic!("e2e did not run: {why} (or set LINK_E2E_SKIP=1 to skip this test)");
    }
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    // The snapshot has BUILD files, so it lives outside the workspace and is removed afterwards, also on a failure.
    let work = env::temp_dir().join(format!("link-e2e-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    let _guard = Scratch(work.clone());
    let (snap, out_dir) = (work.join("runtime"), work.join("gen"));
    fs::create_dir_all(&snap).unwrap();
    fs::create_dir_all(&out_dir).unwrap();
    sh(&work, "sh", &s(&["-c", &format!("git -C {} archive HEAD src | tar -x -C {}", runtime.display(), snap.display())]));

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
            "--link_opt=target=c,cpp,config=link.yaml".into(),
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
    let mut a = s(&["-Wall", "-Wextra", "-Werror", "-DTPP_LINK_COUNTERS=1"]);
    inc(&mut a);
    a.extend([e2e.join("c_main.c").display().to_string(), out_dir.join("acme/thermo/v1/thermo.link.c").display().to_string()]);
    a.extend(objs.clone());
    a.extend(["-o".into(), cexe.clone()]);
    sh(&work, "clang", &a);
    let out = sh(&work, &cexe, &[]);
    assert!(out.contains("e2e c ok"), "{out}");
    println!("{out}");

    let mut a = s(&["-std=c++20", "-Wall", "-Wextra", "-Werror", "-fno-exceptions", "-fno-rtti", "-DTPP_LINK_COUNTERS=1"]);
    inc(&mut a);
    a.push(e2e.join("cpp_main.cc").display().to_string());
    a.extend(objs);
    a.extend(["-o".into(), cppexe.clone()]);
    sh(&work, "clang++", &a);
    let out = sh(&work, &cppexe, &[]);
    assert!(out.contains("e2e cpp ok"), "{out}");
    println!("{out}");
}
