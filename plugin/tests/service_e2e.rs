//! End to end of the C service API (generator.md 12.7 and 12.11): the plugin writes the service files of the two_services_one_package case
//! for role=device and for role=host, clang builds them with the runtime's core, frame code and hub, and tests/e2e/service holds the device program,
//! the host program and a driver that run in one process over an in-memory wire. The payload codecs are written by hand (payload.h).
//! The host run has other C prefixes (h_thermo_link, h_device_link, table htab) only so that both roles can be linked into one program.

use std::path::PathBuf;
use std::{env, fs};

mod support;
use support::service::{cc, generate, link_and_run, runtime_objects};
use support::{Scratch, runtime_snapshot};

const PROTOS: [&str; 2] = ["acme/thermo/v1/device.proto", "acme/thermo/v1/thermo.proto"];

#[test]
fn two_services_of_c_device_and_host_run_over_the_memory_wire() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let work = env::temp_dir().join(format!("link-service-e2e-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(&work).unwrap();
    let _guard = Scratch(work.clone());
    let Some(snap) = runtime_snapshot("service e2e", &work) else { return };
    let case = manifest.join("tests/cases/two_services_one_package");
    let (dev, host, e2e, rt) = (work.join("gen_device"), work.join("gen_host"), manifest.join("tests/e2e/service"), snap.join("src"));
    let yaml = fs::read_to_string(case.join("link.yaml")).unwrap();
    let host_yaml = yaml
        .replace("c_prefix: thermo_link\n", "c_prefix: h_thermo_link\n  - match: \"acme.thermo.v1.Device\"\n    c_prefix: h_device_link\n")
        + "table:\n  name: htab\n  c_prefix: h_table\n";
    fs::write(work.join("host.yaml"), host_yaml).unwrap();
    generate(&case, &case.join("link.yaml"), "device", &PROTOS, &dev);
    generate(&case, &work.join("host.yaml"), "host", &PROTOS, &host);
    let codecs = fs::read_to_string(e2e.join("codecs.h")).unwrap();
    let renamed = codecs
        .replace("thermo_link", "h_thermo_link")
        .replace("THERMO_LINK", "H_THERMO_LINK")
        .replace("device_link", "h_device_link")
        .replace("DEVICE_LINK", "H_DEVICE_LINK");
    fs::write(work.join("codecs_host.h"), renamed).unwrap();

    let mut objs = runtime_objects(&work, &snap);
    for (out, prefix, table) in [(&dev, "d", "link.table.c"), (&host, "h", "htab.table.c")] {
        for f in ["acme/thermo/v1/Thermometer.service.c", "acme/thermo/v1/Device.service.c", table] {
            objs.push(cc(&work, &out.join(f), &[out, &rt, &e2e], &format!("{prefix}_{}", f.replace('/', "_"))));
        }
    }
    objs.push(cc(&work, &e2e.join("device.c"), &[&dev, &rt, &e2e], "device"));
    objs.push(cc(&work, &e2e.join("host.c"), &[&host, &rt, &e2e, &work], "host"));
    objs.push(cc(&work, &e2e.join("main.c"), &[&dev, &host, &rt, &e2e], "main"));
    let out = link_and_run(&work, objs, "service_e2e");
    assert!(out.contains("service e2e ok"), "{out}");
    println!("{out}");
}
