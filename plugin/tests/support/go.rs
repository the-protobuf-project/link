//! Helpers of the Go tests: the runtime checkout, a temporary module that replaces it, and a run of the plugin into a folder.

use super::{Scratch, try_sh};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

/// The folder of runtime-go's link module (LINK_GO_RUNTIME). Without it the test `name` prints one line and this returns None;
/// under LINK_GO_REQUIRE=1 it panics instead.
pub fn runtime(name: &str) -> Option<PathBuf> {
    let dir = env::var("LINK_GO_RUNTIME").ok().filter(|d| Path::new(d).join("go.mod").is_file());
    if dir.is_none() {
        let why = "LINK_GO_RUNTIME is not set to the runtime-go link folder (the one with go.mod)";
        assert!(env::var("LINK_GO_REQUIRE").as_deref() != Ok("1"), "{name} did not run: {why}");
        eprintln!("{name} SKIPPED: {why}; LINK_GO_REQUIRE=1 makes this a failure");
    }
    dir.map(PathBuf::from)
}

/// A scratch directory of its own.
pub fn scratch(tag: &str) -> Scratch {
    let p = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("go-{tag}"));
    let _ = fs::remove_dir_all(&p);
    fs::create_dir_all(&p).unwrap();
    Scratch(p)
}

/// Writes go.mod and go.sum of the module example.test/gen into dir; it replaces the runtime by the checkout.
pub fn module(dir: &Path, runtime: &Path) {
    let go_mod = format!(
        "module example.test/gen\n\ngo 1.26\n\nrequire github.com/the-protobuf-project/runtime-go/link v0.0.0\n\nreplace github.com/the-protobuf-project/runtime-go/link => {}\n",
        runtime.display()
    );
    fs::write(dir.join("go.mod"), go_mod).unwrap();
    fs::copy(runtime.join("go.sum"), dir.join("go.sum")).unwrap();
}

/// Runs the go tool in cwd with no network and no checksum database; the failure text on error.
pub fn go(cwd: &Path, args: &[&str]) -> Result<String, String> {
    let mut c = Command::new("go");
    c.current_dir(cwd).args(args).env("GOFLAGS", "-mod=mod").env("GOPROXY", "off").env("GOSUMDB", "off");
    let o = c.output().map_err(|e| format!("go: {e}"))?;
    let text = format!("{}{}", String::from_utf8_lossy(&o.stdout), String::from_utf8_lossy(&o.stderr));
    if o.status.success() { Ok(text) } else { Err(format!("go {} failed:\n{text}", args.join(" "))) }
}

/// Runs protoc with the plugin on the protos of a case directory (or any directory with proto/) into out; config is the path of
/// the link.yaml. The error is the text of protoc.
pub fn generate(dir: &Path, params: &str, out: &Path) -> Result<(), String> {
    let mut protos = vec![];
    collect(&dir.join("proto"), &dir.join("proto"), &mut protos);
    protos.sort();
    let tests = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests");
    let protoc = env::var("PROTOC").unwrap_or("/opt/homebrew/bin/protoc".into());
    let args: Vec<String> = [
        format!("--plugin=protoc-gen-link={}", env!("CARGO_BIN_EXE_protoc-gen-link")),
        "-I".into(),
        "proto".into(),
        "-I".into(),
        tests.join("common").display().to_string(),
        format!("--link_out={}", out.display()),
        format!("--link_opt={params}"),
    ]
    .into_iter()
    .chain(protos.iter().map(|p| format!("proto/{p}")))
    .collect();
    try_sh(dir, &protoc, &args).map(|_| ())
}

fn collect(dir: &Path, base: &Path, out: &mut Vec<String>) {
    for e in fs::read_dir(dir).unwrap().flatten() {
        let p = e.path();
        if p.is_dir() { collect(&p, base, out) } else { out.push(p.strip_prefix(base).unwrap().display().to_string()) }
    }
}

/// The files below dir whose name ends with the suffix, as paths relative to dir, sorted.
pub fn find(dir: &Path, suffix: &str) -> Vec<PathBuf> {
    fn walk(d: &Path, base: &Path, out: &mut Vec<PathBuf>) {
        let Ok(rd) = fs::read_dir(d) else { return };
        for e in rd.flatten() {
            let p = e.path();
            if p.is_dir() { walk(&p, base, out) } else { out.push(p.strip_prefix(base).unwrap().to_path_buf()) }
        }
    }
    let mut v = vec![];
    walk(dir, dir, &mut v);
    v.retain(|p| p.to_string_lossy().ends_with(suffix));
    v.sort();
    v
}
