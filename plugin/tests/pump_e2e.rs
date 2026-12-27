//! End to end of the generated C service for the three streaming shapes (generator.md 12.7 and 12.11): the case stream_service (Pump: Push, Pull and Chat) generated for role=device and
//! role=host, built with the runtime's core, frame code and hub, and run over the in-memory wire by tests/e2e/pump: items both ways in order, credit with a slow consumer on each side,
//! the final reply, a failure from each side, the END step that is BUSY and runs again after CAN_SEND, and a deadline that ends a served stream once.

use std::path::PathBuf;
use std::{env, fs};

mod support;
use support::service::{cc, generate, link_and_run, runtime_objects};
use support::{Scratch, runtime_snapshot};

const PROTOS: [&str; 1] = ["acme/stream/v1/stream.proto"];

#[test]
fn push_pull_and_chat_run_over_the_memory_wire_with_generated_code() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let work = env::temp_dir().join(format!("link-pump-e2e-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(&work).unwrap();
    let _guard = Scratch(work.clone());
    let Some(snap) = runtime_snapshot("pump e2e", &work) else { return };
    let case = manifest.join("tests/cases/stream_service");
    let (dev, host) = (work.join("gen_device"), work.join("gen_host"));
    let (e2e, wire, rt) = (manifest.join("tests/e2e/pump"), manifest.join("tests/e2e/service"), snap.join("src"));
    let yaml = fs::read_to_string(case.join("link.yaml")).unwrap();
    fs::write(
        work.join("host.yaml"),
        yaml.replace("c_prefix: pump_link\n", "c_prefix: h_pump_link\n") + "table:\n  name: htab\n  c_prefix: h_table\n",
    )
    .unwrap();
    generate(&case, &case.join("link.yaml"), "device", &PROTOS, &dev);
    generate(&case, &work.join("host.yaml"), "host", &PROTOS, &host);
    let codecs = fs::read_to_string(e2e.join("codecs.h")).unwrap();
    fs::write(work.join("codecs_host.h"), codecs.replace("pump_link", "h_pump_link").replace("PUMP_LINK", "H_PUMP_LINK")).unwrap();

    let mut objs = runtime_objects(&work, &snap);
    for (out, prefix, table) in [(&dev, "d", "link.table.c"), (&host, "h", "htab.table.c")] {
        for f in ["acme/stream/v1/stream.service.c", table] {
            objs.push(cc(&work, &out.join(f), &[out, &rt, &e2e], &format!("{prefix}_{}", f.replace('/', "_"))));
        }
    }
    objs.push(cc(&work, &e2e.join("device.c"), &[&dev, &rt, &e2e, &wire], "device"));
    objs.push(cc(&work, &e2e.join("host.c"), &[&host, &rt, &e2e, &wire, &work], "host"));
    objs.push(cc(&work, &e2e.join("main.c"), &[&rt, &e2e, &wire], "main"));
    let out = link_and_run(&work, objs, "pump_e2e");
    assert!(out.contains("pump e2e ok"), "{out}");
    println!("{out}");
}
