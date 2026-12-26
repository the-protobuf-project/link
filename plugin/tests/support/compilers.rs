//! Runs the plugin under protoc and under kiln on the same input, for the tests that compare the two.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

/// The two compilers.
pub struct Tools {
    /// The protoc program.
    pub protoc: PathBuf,
    /// The kiln program.
    pub kiln: PathBuf,
}

fn on_path(name: &str) -> Option<PathBuf> {
    env::split_paths(&env::var_os("PATH")?).map(|d| d.join(name)).find(|p| p.is_file())
}

/// The compilers: protoc from PROTOC or PATH, kiln from LINK_KILN or PATH. When one is missing the test prints
/// "name SKIPPED: why" and gets None; with LINK_COMPARE_REQUIRE=1 it panics instead, so CI cannot pass by skipping.
pub fn tools(name: &str) -> Option<Tools> {
    let find = |var: &str, prog: &str| env::var_os(var).map(PathBuf::from).filter(|p| p.is_file()).or_else(|| on_path(prog));
    let (protoc, kiln) = (find("PROTOC", "protoc"), find("LINK_KILN", "kiln"));
    if let (Some(protoc), Some(kiln)) = (protoc.clone(), kiln.clone()) {
        let v = Command::new(&kiln).arg("--version").output().map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string());
        eprintln!("{name}: protoc {}, {}", protoc.display(), v.unwrap_or_default());
        return Some(Tools { protoc, kiln });
    }
    let why = format!(
        "protoc {}, kiln {}; set PROTOC and LINK_KILN or put both on PATH",
        protoc.map_or("not found".into(), |p| p.display().to_string()),
        kiln.map_or("not found".into(), |p| p.display().to_string())
    );
    if env::var("LINK_COMPARE_REQUIRE").is_ok_and(|v| v == "1") {
        panic!("{name}: {why}");
    }
    eprintln!("{name} SKIPPED: {why}");
    None
}

/// One input: the files, the import directories and the parameter string; every path is relative to cwd or absolute.
pub struct Input<'a> {
    /// The working directory of the compiler.
    pub cwd: &'a Path,
    /// The import directories (-I).
    pub includes: Vec<PathBuf>,
    /// The proto files to generate, as the import directories name them.
    pub protos: Vec<String>,
    /// The plugin parameter.
    pub params: String,
}

fn text(o: &std::process::Output) -> String {
    format!("{}{}", String::from_utf8_lossy(&o.stdout), String::from_utf8_lossy(&o.stderr))
}

/// protoc with the plugin; Ok(stderr) or Err(stderr).
pub fn protoc(t: &Tools, i: &Input, out: &Path) -> Result<String, String> {
    fs::create_dir_all(out).unwrap();
    let mut c = Command::new(&t.protoc);
    c.current_dir(i.cwd).arg(format!("--plugin=protoc-gen-link={}", env!("CARGO_BIN_EXE_protoc-gen-link")));
    for d in &i.includes {
        c.arg("-I").arg(d);
    }
    let o = c.arg(format!("--link_out={}", out.display())).arg(format!("--link_opt={}", i.params)).args(&i.protos).output().unwrap();
    if o.status.success() { Ok(text(&o)) } else { Err(text(&o)) }
}

/// "key=value,more,key=value" as kiln wants it: one -C link.key=value for each key; a token without = goes on the
/// value before it, as the plugin reads it, so kiln joins them with commas into the same string.
fn kiln_params(params: &str) -> Vec<String> {
    let mut v: Vec<String> = vec![];
    for tok in params.split(',').filter(|t| !t.is_empty()) {
        match (tok.contains('='), v.last_mut()) {
            (false, Some(last)) => *last = format!("{last},{tok}"),
            _ => v.push(format!("link.{tok}")),
        }
    }
    v
}

/// kiln with the plugin; Ok(stderr) or Err(stderr).
pub fn kiln(t: &Tools, i: &Input, out: &Path) -> Result<String, String> {
    fs::create_dir_all(out).unwrap();
    let bin = PathBuf::from(env!("CARGO_BIN_EXE_protoc-gen-link"));
    let path = env::join_paths(
        [bin.parent().unwrap().to_path_buf()].into_iter().chain(env::split_paths(&env::var_os("PATH").unwrap_or_default())),
    );
    let mut c = Command::new(&t.kiln);
    c.current_dir(i.cwd).env("PATH", path.unwrap()).env("KILN_PLUGIN_CACHE", "off").arg(format!("--emit=link={}", out.display()));
    for d in &i.includes {
        c.arg("-I").arg(d);
    }
    for p in kiln_params(&i.params) {
        c.arg("-C").arg(p);
    }
    let o = c.args(&i.protos).output().unwrap();
    if o.status.success() { Ok(text(&o)) } else { Err(text(&o)) }
}

/// Every file under dir, by relative path.
pub fn tree(dir: &Path) -> BTreeMap<PathBuf, Vec<u8>> {
    fn walk(d: &Path, base: &Path, out: &mut BTreeMap<PathBuf, Vec<u8>>) {
        for e in fs::read_dir(d).into_iter().flatten().flatten() {
            let p = e.path();
            if p.is_dir() {
                walk(&p, base, out)
            } else {
                out.insert(p.strip_prefix(base).unwrap().into(), fs::read(&p).unwrap());
            }
        }
    }
    let mut m = BTreeMap::new();
    walk(dir, dir, &mut m);
    m
}
