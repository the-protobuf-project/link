//! End to end of the C service API (generator.md 12.7 and 12.11): the plugin writes the service files of the two_services_one_package case
//! for role=device and for role=host, clang builds them with the runtime's core, frame code and hub, and tests/e2e/service holds the device program,
//! the host program and a driver that run in one process over an in-memory wire. The payload codecs are written by hand (payload.h).
//! The build is in support/two.rs; service_nostream.rs runs the unary and topic members of the same programs with streaming built out of the runtime.

mod support;
use support::two::run_two_services;

#[test]
fn two_services_of_c_device_and_host_run_over_the_memory_wire() {
    let Some(out) = run_two_services("service e2e", "main.c", &[]) else { return };
    assert!(out.contains("service e2e ok"), "{out}");
    println!("{out}");
}
