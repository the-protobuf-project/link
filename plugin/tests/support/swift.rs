//! Helpers of the Swift tests: the runtime checkout, a temporary package that depends on it, and a locked run of swift.

use super::{Scratch, try_sh};
use std::path::{Path, PathBuf};
use std::{env, fs};

/// The Swift settings of the generated targets: Swift 6 mode, warnings as errors, and the upcoming features the runtime uses.
const SETTINGS: &str = ".swiftLanguageMode(.v6), .treatAllWarnings(as: .error), .enableUpcomingFeature(\"ExistentialAny\"), \
.enableUpcomingFeature(\"InternalImportsByDefault\"), .enableUpcomingFeature(\"MemberImportVisibility\"), \
.enableUpcomingFeature(\"NonisolatedNonsendingByDefault\")";

/// The folder of runtime-swift (LINK_SWIFT_RUNTIME, the one with Package.swift). Without it the test `name` prints one line and
/// this returns None; under LINK_SWIFT_REQUIRE=1 it panics instead.
pub fn runtime(name: &str) -> Option<PathBuf> {
    let dir = env::var("LINK_SWIFT_RUNTIME").ok().filter(|d| Path::new(d).join("Package.swift").is_file());
    if dir.is_none() {
        let why = "LINK_SWIFT_RUNTIME is not set to the runtime-swift folder (the one with Package.swift)";
        assert!(env::var("LINK_SWIFT_REQUIRE").as_deref() != Ok("1"), "{name} did not run: {why}");
        eprintln!("{name} SKIPPED: {why}; LINK_SWIFT_REQUIRE=1 makes this a failure");
    }
    dir.map(PathBuf::from)
}

/// A scratch directory of its own.
pub fn scratch(tag: &str) -> Scratch {
    let p = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("swift-{tag}"));
    let _ = fs::remove_dir_all(&p);
    fs::create_dir_all(&p).unwrap();
    Scratch(p)
}

/// The generated files of a golden case.
pub fn golden(case: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/cases").join(case).join("golden")
}

/// Runs a shell command in cwd, inside the lock directory LINK_SWIFT_LOCK when it is set (one swift build at a time on a machine
/// that shares its disk); a lock older than 25 minutes is taken over. The text of the command on success, or the failure.
pub fn locked(cwd: &Path, command: &str) -> Result<String, String> {
    let script = match env::var("LINK_SWIFT_LOCK") {
        Ok(l) => format!(
            "LOCK='{l}'; find \"$LOCK\" -maxdepth 0 -mmin +25 -exec rmdir {{}} \\; 2>/dev/null; until mkdir \"$LOCK\" 2>/dev/null; do sleep 15; done; {command}; rc=$?; rmdir \"$LOCK\"; exit $rc"
        ),
        Err(_) => command.to_string(),
    };
    try_sh(cwd, "sh", &["-c".into(), script]).map_err(|e| {
        // The compiler's own command lines are long; the lines that name an error are enough.
        let kept: Vec<&str> = e.lines().filter(|l| l.contains("error") && !l.contains("-frontend")).take(30).collect();
        if kept.is_empty() { e.chars().take(3000).collect() } else { kept.join("\n") }
    })
}

/// Writes a package of the runtime dependency, one library target for each (name, golden case), a file of Swift for each of the
/// extra files of a target, and, when e2e is given, the executable target e2e that depends on all of them.
pub fn package(dir: &Path, runtime: &Path, targets: &[(&str, &str)], e2e: Option<&Path>) {
    let id = runtime.file_name().unwrap().to_string_lossy().to_lowercase();
    let product = |n: &str| format!(".product(name: \"{n}\", package: \"{id}\")");
    let mut text = format!(
        "// swift-tools-version: 6.4\nimport PackageDescription\nlet settings: [SwiftSetting] = [{SETTINGS}]\nlet package = Package(\n    name: \"gen\",\n    platforms: [.macOS(.v15)],\n    dependencies: [.package(path: \"{}\")],\n    targets: [\n",
        runtime.display()
    );
    let names: Vec<String> = targets.iter().map(|(n, _)| format!("\"{n}\"")).collect();
    for (name, case) in targets {
        let src = dir.join("Sources").join(name);
        fs::create_dir_all(&src).unwrap();
        for e in fs::read_dir(golden(case)).unwrap().flatten() {
            if e.path().extension().is_some_and(|x| x == "swift") {
                fs::copy(e.path(), src.join(e.file_name())).unwrap();
            }
        }
        text += &format!("        .target(name: \"{name}\", dependencies: [{}], swiftSettings: settings),\n", product("Link"));
    }
    if let Some(main) = e2e {
        let src = dir.join("Sources/e2e");
        fs::create_dir_all(&src).unwrap();
        fs::copy(main, src.join("main.swift")).unwrap();
        let deps = [names.join(", "), product("Link"), product("LinkMemory")].join(", ");
        text += &format!("        .executableTarget(name: \"e2e\", dependencies: [{deps}], swiftSettings: settings),\n");
    }
    fs::write(dir.join("Package.swift"), text + "    ]\n)\n").unwrap();
}
