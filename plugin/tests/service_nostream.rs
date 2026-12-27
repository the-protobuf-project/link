//! The generated C service with the runtime built WITHOUT streaming (-DTPP_LINK_STREAMING=0 for the core, the hub and the generated files): the two programs of
//! tests/e2e/service run their topic and unary members over the memory wire (main_nostream.c); the stream method is refused by the caller, and nothing else changes.

mod support;
use support::two::run_two_services;

#[test]
fn the_generated_c_builds_and_runs_its_unary_and_topic_members_without_streaming() {
    let Some(out) = run_two_services("service nostream", "main_nostream.c", &["-DTPP_LINK_STREAMING=0"]) else { return };
    assert!(out.contains("service nostream ok"), "{out}");
    println!("{out}");
}
