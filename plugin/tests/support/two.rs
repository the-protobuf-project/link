//! The two programs of tests/e2e/service (generator.md 12.11) generated for role=device and role=host and built with the runtime's core, frame code and hub: shared by
//! service_e2e.rs (the whole run) and service_nostream.rs (a runtime built with TPP_LINK_STREAMING=0). The host run has other C prefixes (h_thermo_link, h_device_link,
//! table htab) only so that both roles can be linked into one program.

use std::path::PathBuf;
use std::{env, fs};

use super::service::{cc_with, generate, link_and_run, runtime_sources};
use super::{Scratch, runtime_snapshot};

const PROTOS: [&str; 2] = ["acme/thermo/v1/device.proto", "acme/thermo/v1/thermo.proto"];

/// Builds the runtime, the generated files of both roles and the programs of tests/e2e/service with main (a file of that directory) and the compiler flags (all of them
/// get the flags, the runtime too), runs it and returns its output; None when the runtime checkout is missing and LINK_E2E_SKIP=1 says to go without it.
pub fn run_two_services(name: &str, main: &str, flags: &[&str]) -> Option<String> {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let work = env::temp_dir().join(format!("link-{}-{}", name.replace(' ', "-"), std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(&work).unwrap();
    let _guard = Scratch(work.clone());
    let snap = runtime_snapshot(name, &work)?;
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

    let mut objs: Vec<String> =
        runtime_sources(&snap).iter().enumerate().map(|(i, c)| cc_with(&work, c, &[&rt], &format!("rt{i}"), flags)).collect();
    for (out, prefix, table) in [(&dev, "d", "link.table.c"), (&host, "h", "htab.table.c")] {
        for f in ["acme/thermo/v1/Thermometer.service.c", "acme/thermo/v1/Device.service.c", table] {
            objs.push(cc_with(&work, &out.join(f), &[out, &rt, &e2e], &format!("{prefix}_{}", f.replace('/', "_")), flags));
        }
    }
    objs.push(cc_with(&work, &e2e.join("device.c"), &[&dev, &rt, &e2e], "device", flags));
    objs.push(cc_with(&work, &e2e.join("host.c"), &[&host, &rt, &e2e, &work], "host", flags));
    objs.push(cc_with(&work, &e2e.join(main), &[&dev, &host, &rt, &e2e], "main", flags));
    Some(link_and_run(&work, objs, "two_services"))
}
