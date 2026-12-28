//! The generated Swift of the golden cases compiles against runtime-swift in Swift 6 mode with warnings as errors, and the host and
//! the device of the starter run against each other over the memory driver: a call, a server stream and a topic (tests/e2e/swift).
//! Skipped with one line without LINK_SWIFT_RUNTIME; LINK_SWIFT_REQUIRE=1 makes that a failure. LINK_SWIFT_LOCK, when set, is a
//! directory used as a lock: one swift build at a time.

mod support;

use std::path::PathBuf;
use support::swift::{locked, package, runtime, scratch};

/// Every golden case of the target, as a module of its own: two cases write the same type names.
const TARGETS: [(&str, &str); 8] = [
    ("SwiftStream", "swift_stream"),
    ("StarterHost", "swift_starter_host"),
    ("StarterDevice", "swift_starter_device"),
    ("SwiftTopics", "swift_topics"),
    ("SwiftTwoServices", "swift_two_services"),
    ("SwiftStarterUpdatesHost", "swift_starter_updates_host"),
    ("SwiftBenchHost", "swift_bench_host"),
    ("SwiftKeyword", "swift_keyword"),
];

#[test]
fn the_generated_files_compile_and_the_host_and_the_device_talk_over_the_memory_driver() {
    let name = "the_generated_files_compile_and_the_host_and_the_device_talk_over_the_memory_driver";
    let Some(rt) = runtime(name) else { return };
    let s = scratch("e2e");
    let main = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/e2e/swift/main.swift");
    package(&s.0, &rt, &TARGETS, Some(&main));
    locked(&s.0, "swift build --disable-sandbox 2>&1").unwrap_or_else(|e| panic!("{e}"));
    let text = locked(&s.0, ".build/debug/e2e 2>&1").unwrap_or_else(|e| panic!("{e}"));
    eprintln!("{text}");
    assert_eq!(text.lines().filter(|l| l.starts_with("ok ")).count(), 6, "{text}");
    assert!(text.trim_end().ends_with("all ok"), "{text}");
}

/// An application type named like a type of the runtime (Method, Topic, Subscription) in the module of the generated files.
#[test]
fn a_type_of_the_application_named_like_one_of_the_runtime_does_not_stop_the_generated_files() {
    let name = "a_type_of_the_application_named_like_one_of_the_runtime_does_not_stop_the_generated_files";
    let Some(rt) = runtime(name) else { return };
    let s = scratch("shadow");
    package(&s.0, &rt, &[("Shadow", "swift_starter_host")], None);
    let own = "struct Method {}\nstruct Topic {}\nstruct Subscription {}\nstruct CallContext {}\nstruct Duration {}\n";
    std::fs::write(s.0.join("Sources/Shadow/Own.swift"), own).unwrap();
    locked(&s.0, "swift build --disable-sandbox 2>&1").unwrap_or_else(|e| panic!("{e}"));
}
