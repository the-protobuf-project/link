//! Run-time test of the generated C++ service (case cpp_stream, role both) over the memory wire of runtime-cpp: a client-stream method (Push) and a bidi method
//! (Chat) called by the host and served by the device: the items both ways in order, credit with a slow consumer on each side, the final reply, a failure from
//! each side. The program is tests/e2e/cpp_pump; the messages are written by hand there. Needs clang and the runtime checkout; LINK_E2E_SKIP=1 skips it.

mod support;

use std::path::PathBuf;
use support::cpp::{cxx, extract, objects};
use support::{sh, try_sh};

#[test]
fn push_and_chat_run_with_the_headers_the_plugin_wrote() {
    let Some((work, _g)) = extract("pump", &[]) else { return };
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let (golden, prog) = (root.join("tests/cases/cpp_stream/golden"), root.join("tests/e2e/cpp_pump"));
    let mut objs = objects(&work);
    let exe = work.join("pump").display().to_string();
    let mut a = cxx(&work.join("rt"), &[&golden, &prog], &["-DTPP_LINK_COUNTERS=1"]);
    a.push(prog.join("main.cc").display().to_string());
    a.append(&mut objs);
    a.extend(["-pthread".into(), "-o".into(), exe.clone()]);
    sh(&work, "clang++", &a);
    let out = try_sh(&work, &exe, &[]).unwrap_or_else(|e| panic!("{e}"));
    assert!(out.contains("cpp pump e2e ok"), "{out}");
}
