//! Helpers of the Rust tests: the runtime checkout, a temporary crate that depends on it, and cargo run offline with one target
//! directory below the plugin's target folder, so that the runtime compiles once (generator.md 12.16, "Tests").

use super::{Scratch, try_sh};
use std::path::{Path, PathBuf};
use std::{env, fs};

/// The folder of the package tpp-link of runtime-rs (LINK_RUST_RUNTIME). Without it the test `name` prints one line and this returns
/// None; under LINK_RUST_REQUIRE=1 it panics instead.
pub fn runtime(name: &str) -> Option<PathBuf> {
    let dir = env::var("LINK_RUST_RUNTIME").ok().filter(|d| Path::new(d).join("Cargo.toml").is_file());
    if dir.is_none() {
        let why = "LINK_RUST_RUNTIME is not set to the runtime-rs link folder (the one with Cargo.toml)";
        assert!(env::var("LINK_RUST_REQUIRE").as_deref() != Ok("1"), "{name} did not run: {why}");
        eprintln!("{name} SKIPPED: {why}; LINK_RUST_REQUIRE=1 makes this a failure");
    }
    dir.map(PathBuf::from)
}

/// A scratch directory of its own.
pub fn scratch(tag: &str) -> Scratch {
    let p = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("rust-{tag}"));
    let _ = fs::remove_dir_all(&p);
    fs::create_dir_all(&p).unwrap();
    Scratch(p)
}

/// Writes Cargo.toml and Cargo.lock of a crate with a path dependency on the runtime into dir. The lock is the one of the workspace
/// of the runtime, so that cargo resolves the same versions without the network; extra is the text of more dependencies.
pub fn krate(dir: &Path, runtime: &Path, extra: &str) {
    let manifest = format!(
        "[package]\nname = \"gen-test\"\nversion = \"0.0.0\"\nedition = \"2024\"\npublish = false\n\n[workspace]\n\n[dependencies]\ntpp-link = {{ path = \"{}\", features = [\"program\", \"memory\"] }}\n{extra}",
        runtime.display()
    );
    fs::write(dir.join("Cargo.toml"), manifest).unwrap();
    fs::create_dir_all(dir.join("src")).unwrap();
    fs::copy(runtime.parent().unwrap().join("Cargo.lock"), dir.join("Cargo.lock")).unwrap();
}

/// Stops the test when less than 5000 MB are free on the disk of the build.
fn disk() {
    let df = try_sh(Path::new("/"), "df", &["-m".to_string(), "/".to_string()]).unwrap_or_default();
    let free: u64 = df.lines().last().and_then(|l| l.split_whitespace().nth(3)).and_then(|n| n.parse().ok()).unwrap_or(u64::MAX);
    eprintln!("df -m /: {} MB free", if free == u64::MAX { 0 } else { free });
    assert!(free >= 5000, "less than 5000 MB free: the build of the Rust tests is not started");
}

/// Runs cargo offline in cwd with the shared target directory; the output on success, the failure text on error.
pub fn cargo(cwd: &Path, args: &[&str]) -> Result<String, String> {
    disk();
    let target = Path::new(env!("CARGO_MANIFEST_DIR")).join("target/rust-link");
    let mut a: Vec<String> = vec!["--offline".into()];
    a.extend(args.iter().map(|s| s.to_string()));
    let mut c = std::process::Command::new("cargo");
    c.current_dir(cwd).args(&a).env("CARGO_TARGET_DIR", target).env("CARGO_INCREMENTAL", "0");
    c.env("CARGO_PROFILE_DEV_DEBUG", "0").env("CARGO_PROFILE_TEST_DEBUG", "0").env_remove("RUSTFLAGS");
    let o = c.output().map_err(|e| format!("cargo: {e}"))?;
    let text = format!("{}{}", String::from_utf8_lossy(&o.stdout), String::from_utf8_lossy(&o.stderr));
    if o.status.success() { Ok(text) } else { Err(format!("cargo {} failed:\n{text}", args.join(" "))) }
}
