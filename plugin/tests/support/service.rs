//! Helpers of the end-to-end tests of the C service API (service_e2e.rs, service_e2e_pump.rs): protoc with the plugin, clang with the strict
//! flags, and the C files of the runtime snapshot that a program needs.

use std::path::{Path, PathBuf};
use std::{env, fs};

use super::{s, sh};

/// Runs protoc with the plugin on protos (paths below the proto directory of the case) for target c, api=service and one role, into out.
pub fn generate(case: &Path, yaml: &Path, role: &str, protos: &[&str], out: &Path) {
    generate_for(case, yaml, "c", role, protos, out);
}

/// Like [`generate`] for any target (c, cpp, ...).
pub fn generate_for(case: &Path, yaml: &Path, target: &str, role: &str, protos: &[&str], out: &Path) {
    fs::create_dir_all(out).unwrap();
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let protoc = env::var("PROTOC").unwrap_or("/opt/homebrew/bin/protoc".into());
    let mut a = vec![
        format!("--plugin=protoc-gen-link={}", env!("CARGO_BIN_EXE_protoc-gen-link")),
        "-I".into(),
        "proto".into(),
        "-I".into(),
        manifest.join("tests/common").display().to_string(),
        format!("--link_out={}", out.display()),
        format!("--link_opt=target={target},config={},api=service,role={role}", yaml.display()),
    ];
    a.extend(protos.iter().map(|p| p.to_string()));
    sh(case, &protoc, &a);
}

/// Compiles one C file into work/NAME.o as C11 with the strict flags and the include directories; returns the object.
pub fn cc(work: &Path, src: &Path, incs: &[&Path], name: &str) -> String {
    cc_with(work, src, incs, name, &[])
}

/// Like [`cc`] with more compiler flags (-D...) after the strict ones.
pub fn cc_with(work: &Path, src: &Path, incs: &[&Path], name: &str, flags: &[&str]) -> String {
    let o = work.join(format!("{name}.o")).display().to_string();
    let mut a = s(&["-std=c11", "-Wall", "-Wextra", "-Wpedantic", "-Werror", "-DTPP_LINK_COUNTERS=1", "-c", "-O0"]);
    a.extend(s(flags));
    for i in incs {
        a.extend(["-I".to_string(), i.display().to_string()]);
    }
    a.extend([src.display().to_string(), "-o".into(), o.clone()]);
    sh(work, "clang", &a);
    o
}

/// The C files of the runtime snapshot that a program links: the hub, the core and the frame code.
pub fn runtime_sources(snap: &Path) -> Vec<PathBuf> {
    let src = snap.join("src");
    let mut v = vec![src.join("hub.c")];
    for d in ["tpp/link/core", "tpp/link/frame"] {
        let mut c: Vec<PathBuf> =
            fs::read_dir(src.join(d)).unwrap().flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|x| x == "c")).collect();
        c.sort();
        v.extend(c);
    }
    v
}

/// Compiles the runtime sources of the snapshot; returns their objects.
pub fn runtime_objects(work: &Path, snap: &Path) -> Vec<String> {
    let rt = snap.join("src");
    runtime_sources(snap).iter().enumerate().map(|(i, c)| cc(work, c, &[&rt], &format!("rt{i}"))).collect()
}

/// Links the objects into work/NAME and runs it; returns its output.
pub fn link_and_run(work: &Path, objs: Vec<String>, name: &str) -> String {
    let exe = work.join(name).display().to_string();
    let mut a = objs;
    a.extend(["-o".into(), exe.clone()]);
    sh(work, "clang", &a);
    sh(work, &exe, &[])
}
