//! The runtime-cpp checkout and clang++ for the tests of the C++ service API (cpp_service.rs, cpp_services.rs).

use std::path::{Path, PathBuf};
use std::{env, fs};

use super::{Scratch, s, sh};

/// The runtime checkout, or None when LINK_E2E_SKIP=1 says to go without it (LINK_RUNTIME_CPP, else ../../runtime-cpp).
pub fn runtime() -> Option<PathBuf> {
    let beside = concat!(env!("CARGO_MANIFEST_DIR"), "/../../runtime-cpp");
    let rt = PathBuf::from(env::var("LINK_RUNTIME_CPP").unwrap_or(beside.into()));
    if rt.join(".git").exists() {
        return Some(rt);
    }
    assert!(
        env::var("LINK_E2E_SKIP").is_ok_and(|v| v == "1"),
        "no runtime checkout at {}: set LINK_RUNTIME_CPP or LINK_E2E_SKIP=1",
        rt.display()
    );
    None
}

/// A scratch directory with the runtime at HEAD (include, src, hub, drivers, platforms and tests/service) under rt/; the files of remove
/// (paths below rt/link/tests/service) are deleted from it.
pub fn extract(name: &str, remove: &[&str]) -> Option<(PathBuf, Scratch)> {
    let rt = runtime()?;
    let work = env::temp_dir().join(format!("link-cpp-{name}-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(work.join("rt")).unwrap();
    let archive =
        format!("git -C '{}' archive HEAD link/include link/src link/hub link/drivers link/platforms link/tests/service", rt.display());
    sh(&work, "sh", &s(&["-c", &format!("{archive} | tar -x -C '{}'", work.join("rt").display())]));
    for f in remove {
        fs::remove_file(work.join("rt/link/tests/service").join(f)).unwrap();
    }
    Some((work.clone(), Scratch(work)))
}

/// The flags of every C++ file here: the directories of dirs first, then the runtime's.
pub fn cxx(rt: &Path, dirs: &[&Path], extra: &[&str]) -> Vec<String> {
    let mut a = s(&["-std=c++20", "-Wall", "-Wextra", "-Wpedantic", "-Werror", "-fno-exceptions", "-fno-rtti"]);
    a.extend(s(extra));
    for d in dirs.iter().map(|d| d.to_path_buf()).chain([rt.join("link/include"), rt.to_path_buf(), rt.join("link/platforms/boards/host")])
    {
        a.extend(["-I".to_string(), d.display().to_string()]);
    }
    a
}

/// Compiles the C sources of the runtime that the memory driver needs; returns the objects.
pub fn objects(work: &Path) -> Vec<String> {
    let rt = work.join("rt");
    let list = sh(
        work,
        "sh",
        &s(&[
            "-c",
            "cd rt && find link/src link/hub link/drivers/conn link/drivers/shared link/drivers/memory link/platforms/boards/host link/platforms/os/posix -name '*.c' | sort",
        ]),
    );
    let mut objs = vec![];
    for (n, c) in list.lines().enumerate() {
        let o = work.join(format!("c{n}.o")).display().to_string();
        let mut a = s(&["-std=c11", "-O0", "-c", "-DTPP_LINK_COUNTERS=1"]);
        for d in ["link/include", "link/src", "link/hub", "", "link/platforms/boards/host", "link/platforms/os/posix"] {
            a.extend(["-I".to_string(), rt.join(d).display().to_string()]);
        }
        a.extend([rt.join(c).display().to_string(), "-o".into(), o.clone()]);
        sh(work, "clang", &a);
        objs.push(o);
    }
    objs
}
