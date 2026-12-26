#![allow(dead_code)]
//! Helpers shared by the tests that need clang and a snapshot of the runtime (e2e.rs and compile.rs).

pub mod compilers;

use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

/// A directory that is removed when it is dropped.
pub struct Scratch(pub PathBuf);

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// Runs a program in cwd; its output (stdout then stderr) on success, the same text on a failure.
pub fn try_sh(cwd: &Path, prog: &str, args: &[String]) -> Result<String, String> {
    let o = Command::new(prog).current_dir(cwd).args(args).output().map_err(|e| format!("{prog}: {e}"))?;
    let text = format!("{}{}", String::from_utf8_lossy(&o.stdout), String::from_utf8_lossy(&o.stderr));
    if o.status.success() { Ok(text) } else { Err(format!("{prog} failed ({}):\n{text}", args.last().map_or("", |a| a.as_str()))) }
}

/// Like [`try_sh`], but a failure panics.
pub fn sh(cwd: &Path, prog: &str, args: &[String]) -> String {
    try_sh(cwd, prog, args).unwrap_or_else(|e| panic!("{e}"))
}

/// Owned strings from literals.
pub fn s(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}

/// Extracts link/include and link/src of the runtime checkout (LINK_RUNTIME_CPP, else ../../runtime-cpp) at HEAD, merged,
/// into work/runtime/src and returns work/runtime.
/// Without the checkout the test `name` panics, or, with LINK_E2E_SKIP=1, prints "SKIPPED" and this returns None.
pub fn runtime_snapshot(name: &str, work: &Path) -> Option<PathBuf> {
    let beside = concat!(env!("CARGO_MANIFEST_DIR"), "/../../runtime-cpp");
    let runtime = PathBuf::from(env::var("LINK_RUNTIME_CPP").unwrap_or(beside.into()));
    if !runtime.join(".git").exists() {
        let why =
            format!("the runtime checkout {} is not a git checkout; set LINK_RUNTIME_CPP to the runtime-cpp checkout", runtime.display());
        if env::var("LINK_E2E_SKIP").is_ok_and(|v| v == "1") {
            eprintln!("{name} SKIPPED: {why}");
            return None;
        }
        panic!("{name} did not run: {why} (or set LINK_E2E_SKIP=1 to skip this test)");
    }
    // The snapshot has BUILD files, so it lives outside the workspace.
    let snap = work.join("runtime");
    let src = snap.join("src");
    fs::create_dir_all(&src).unwrap();
    let archive = format!("git -C '{}' archive HEAD link/include link/src", runtime.display());
    sh(work, "sh", &s(&["-c", &format!("{archive} | tar -x --strip-components=2 -C '{}'", src.display())]));
    Some(snap)
}
