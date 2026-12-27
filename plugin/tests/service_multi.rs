//! Several services of the C service API in ONE program (generator.md 12.7, 12.13): the case two_services_two_packages (two Thermometers of one short name) generated for
//! role=device and role=host with other prefixes and file names, linked into one process with the runtime's core and hub, and run over the memory wire with every member of
//! both services in both roles (tests/e2e/service_multi/main_two.c). The tables of both sides are equal and the session opens on all six names. A host built from another
//! table (the package b alone; for two_services_one_package the starter alone, main_wrong.c) gets "names differ" (api.md 6.3): the session opens with no usable id,
//! the calls answer UNKNOWN_ID and no handler runs. The case two_services_one_package, device and host, runs in service_e2e.rs.

use std::path::{Path, PathBuf};
use std::{env, fs};

mod support;
use support::service::{cc, generate, link_and_run, runtime_objects};
use support::{Scratch, runtime_snapshot};

fn manifest() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
}

/// The yaml of a case with edits (from, to) and a table of another name (files NAME.table.h, macros and names with the prefix NAME_table... as c_prefix says).
fn yaml_of(case: &Path, edits: &[(&str, &str)], table: &str, prefix: &str) -> String {
    let mut y = fs::read_to_string(case.join("link.yaml")).unwrap();
    for (from, to) in edits {
        assert!(y.contains(from), "the yaml has no {from:?}");
        y = y.replace(from, to);
    }
    format!("{y}table:\n  name: {table}\n  c_prefix: {prefix}\n")
}

/// Generates role of the case with a yaml text into work/NAME; returns the directory.
fn generate_with(case: &Path, work: &Path, name: &str, yaml: &str, role: &str, protos: &[&str]) -> PathBuf {
    let file = work.join(format!("{name}.yaml"));
    fs::write(&file, yaml).unwrap();
    let out = work.join(name);
    generate(case, &file, role, protos, &out);
    out
}

/// Compiles the C files of the generated trees (service files and table units) into objects.
fn compile_all(work: &Path, trees: &[(&Path, &[&str])], incs: &[&Path]) -> Vec<String> {
    let mut objs = vec![];
    for (dir, files) in trees {
        for f in *files {
            let mut all = vec![*dir];
            all.extend(incs);
            objs.push(cc(work, &dir.join(f), &all, &f.replace('/', "_")));
        }
    }
    objs
}

#[test]
fn two_services_of_one_name_in_two_packages_in_one_c_program_device_and_host_over_the_memory_wire() {
    let manifest = manifest();
    let work = env::temp_dir().join(format!("link-service-multi-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(&work).unwrap();
    let _guard = Scratch(work.clone());
    let Some(snap) = runtime_snapshot("service multi", &work) else { return };
    let case = manifest.join("tests/cases/two_services_two_packages");
    let (rt, e2e, multi) = (snap.join("src"), manifest.join("tests/e2e/service"), manifest.join("tests/e2e/service_multi"));
    let protos = ["acme/a/v1/thermo.proto", "acme/b/v1/thermo.proto"];
    let a = ("c_prefix: a_thermo_link\n    file_stem: acme/thermo_a\n", "c_prefix: h_a_thermo_link\n    file_stem: hosts/thermo_a\n");
    let b = ("c_prefix: b_thermo_link\n    file_stem: acme/thermo_b\n", "c_prefix: h_b_thermo_link\n    file_stem: hosts/thermo_b\n");
    let solo = ("c_prefix: b_thermo_link\n    file_stem: acme/thermo_b\n", "c_prefix: s_b_thermo_link\n    file_stem: solo/thermo_b\n");
    let device = generate_with(&case, &work, "device", &fs::read_to_string(case.join("link.yaml")).unwrap(), "device", &protos);
    let host = generate_with(&case, &work, "host", &yaml_of(&case, &[a, b], "htab", "h_table"), "host", &protos);
    let foreign = generate_with(&case, &work, "solo", &yaml_of(&case, &[solo], "solo", "s_table"), "host", &protos[1..]);
    let mut objs = runtime_objects(&work, &snap);
    let incs = [rt.as_path(), multi.as_path(), e2e.as_path()];
    let svc = |dir: &str| [format!("{dir}/thermo_a.service.c"), format!("{dir}/thermo_b.service.c")];
    let (d, h) = (svc("acme"), svc("hosts"));
    objs.extend(compile_all(
        &work,
        &[
            (&device, &[d[0].as_str(), d[1].as_str(), "link.table.c"]),
            (&host, &[h[0].as_str(), h[1].as_str(), "htab.table.c"]),
            (&foreign, &["solo/thermo_b.service.c", "solo.table.c"]),
        ],
        &incs,
    ));
    let mut all = vec![device.as_path(), host.as_path(), foreign.as_path()];
    all.extend(incs);
    objs.push(cc(&work, &multi.join("main_two.c"), &all, "main_two"));
    let exe = work.join("main_two").display().to_string();
    let mut link = objs.clone();
    link.extend(["-o".into(), exe.clone()]);
    support::sh(&work, "clang", &link);
    for (mode, want) in [("agree", "agree: opened on 6 names"), ("refuse", "refuse: names differ")] {
        let out = support::sh(&work, &exe, &[mode.to_string()]);
        assert!(out.contains(want), "{mode}: {out}");
        println!("{out}");
    }
}

#[test]
fn a_host_of_the_starter_alone_is_refused_by_a_device_with_two_services_of_one_package() {
    let manifest = manifest();
    let work = env::temp_dir().join(format!("link-service-wrong-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(&work).unwrap();
    let _guard = Scratch(work.clone());
    let Some(snap) = runtime_snapshot("service wrong", &work) else { return };
    let case = manifest.join("tests/cases/two_services_one_package");
    let starter = manifest.join("tests/cases/starter");
    let (rt, e2e, multi) = (snap.join("src"), manifest.join("tests/e2e/service"), manifest.join("tests/e2e/service_multi"));
    let device_protos = ["acme/thermo/v1/device.proto", "acme/thermo/v1/thermo.proto"];
    let solo = ("c_prefix: thermo_link\n", "c_prefix: s_thermo_link\n    file_stem: solo/thermometer\n");
    let device = generate_with(&case, &work, "device", &fs::read_to_string(case.join("link.yaml")).unwrap(), "device", &device_protos);
    let foreign =
        generate_with(&starter, &work, "solo", &yaml_of(&starter, &[solo], "solo", "s_table"), "host", &["acme/thermo/v1/thermo.proto"]);
    let mut objs = runtime_objects(&work, &snap);
    // The device program and its generated files are the ones of service_e2e.rs, built as there (the payload.h of tests/e2e/service).
    for f in ["acme/thermo/v1/Thermometer.service.c", "acme/thermo/v1/Device.service.c", "link.table.c"] {
        objs.push(cc(&work, &device.join(f), &[&device, &rt, &e2e], &format!("d_{}", f.replace('/', "_"))));
    }
    objs.push(cc(&work, &e2e.join("device.c"), &[&device, &rt, &e2e], "device"));
    for f in ["solo/thermometer.service.c", "solo.table.c"] {
        objs.push(cc(&work, &foreign.join(f), &[&foreign, &rt, &multi, &e2e], &format!("s_{}", f.replace('/', "_"))));
    }
    objs.push(cc(&work, &multi.join("main_wrong.c"), &[&device, &foreign, &rt, &multi, &e2e], "main_wrong"));
    let out = link_and_run(&work, objs, "main_wrong");
    assert!(out.contains("refuse: names differ"), "{out}");
    println!("{out}");
}
