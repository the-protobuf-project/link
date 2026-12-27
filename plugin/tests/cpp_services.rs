//! Several services of the C++ service API in ONE program (generator.md 12.6, 12.13): the cases two_services_one_package and two_services_two_packages
//! generated for role=device and for role=host, both included in one program (the host with other namespaces and file names), and run over the memory
//! wire of runtime-cpp with every member of every service in both roles. The two tables are equal (checked by static_assert), the session opens on all the
//! names, and a host built from another table (the starter alone; the package b alone) gets "names differ" with no usable id, as api.md 6.3 says.
//! Needs clang, protoc and the runtime checkout (LINK_RUNTIME_CPP, else ../../runtime-cpp); LINK_E2E_SKIP=1 skips what needs it.

mod support;
use std::path::{Path, PathBuf};
use std::{env, fs};
use support::cpp::{cxx, extract, objects};
use support::service::generate_for;
use support::sh;

fn manifest() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
}

/// Writes yaml to work/NAME.yaml and runs the plugin (target cpp, api=service, the role) on protos of the case into work/NAME_ROLE.
fn generate_into(case: &Path, work: &Path, name: &str, yaml: &str, role: &str, protos: &[&str]) -> PathBuf {
    let file = work.join(format!("{name}.yaml"));
    fs::write(&file, yaml).unwrap();
    let out = work.join(format!("{name}_{role}"));
    generate_for(case, &file, "cpp", role, protos, &out);
    out
}

/// The yaml of the host: the services of the case with other namespaces and file stems (given as from, to pairs) and a table of another name.
fn host_yaml(yaml: &str, edits: &[(&str, &str)], table: &str) -> String {
    let mut y = yaml.to_string();
    for (from, to) in edits {
        assert!(y.contains(from), "the yaml has no {from:?}");
        y = y.replace(from, to);
    }
    format!("{y}table:\n  name: {table}\n  c_prefix: {table}\n  cpp_namespace: {table}_table\n")
}

/// Generates the device, the host and the foreign host, builds main_cc with them and runs it; returns its output.
fn run(
    name: &str,
    case: &str,
    protos: &[&str],
    edits: &[(&str, &str)],
    foreign: (&str, &[&str], &[(&str, &str)]),
    main_cc: &str,
) -> Option<String> {
    let (work, _guard) = extract(name, &[])?;
    let dir = manifest().join("tests/cases").join(case);
    let yaml = fs::read_to_string(dir.join("link.yaml")).unwrap();
    let device = generate_into(&dir, &work, "device", &yaml, "device", protos);
    let host = generate_into(&dir, &work, "host", &host_yaml(&yaml, edits, "host"), "host", protos);
    let (fcase, fprotos, fedits) = foreign;
    let fdir = manifest().join("tests/cases").join(fcase);
    let fyaml = fs::read_to_string(fdir.join("link.yaml")).unwrap();
    let solo = generate_into(&fdir, &work, "solo", &host_yaml(&fyaml, fedits, "solo"), "host", fprotos);
    let e2e = manifest().join("tests/e2e/cpp_services");
    let mut a = cxx(&work.join("rt"), &[&e2e, &device, &host, &solo], &["-DTPP_LINK_COUNTERS=1"]);
    a.push(e2e.join(main_cc).display().to_string());
    a.extend(objects(&work));
    let exe = work.join("programs").display().to_string();
    a.extend(["-pthread".into(), "-o".into(), exe.clone()]);
    sh(&work, "clang++", &a);
    Some(sh(&work, &exe, &[]))
}

#[test]
fn two_services_of_one_package_in_one_cpp_program_device_and_host_over_the_memory_wire() {
    let thermo = ("services:\n  - match: \"acme.thermo.v1.Thermometer\"\n    c_prefix: thermo_link\n", "");
    let host = (
        thermo.0,
        "services:\n  - match: \"acme.thermo.v1.Thermometer\"\n    c_prefix: h_thermo\n    cpp_namespace: hosts::therm\n    file_stem: hosts/thermometer\n  - match: \"acme.thermo.v1.Device\"\n    c_prefix: h_device\n    cpp_namespace: hosts::dev\n    file_stem: hosts/device\n",
    );
    let solo = ("c_prefix: thermo_link\n", "c_prefix: s_thermo\n    cpp_namespace: solo::therm\n    file_stem: solo/thermometer\n");
    let protos = ["acme/thermo/v1/device.proto", "acme/thermo/v1/thermo.proto"];
    let out = run("one", "two_services_one_package", &protos, &[host], ("starter", &["acme/thermo/v1/thermo.proto"], &[solo]), "one.cc");
    let Some(out) = out else { return };
    assert!(out.contains("cpp services one package ok"), "{out}");
    println!("{out}");
}

#[test]
fn two_services_of_two_packages_in_one_cpp_program_device_and_host_over_the_memory_wire() {
    let host = [
        ("file_stem: acme/thermo_a\n", "file_stem: hosts/thermo_a\n    cpp_namespace: hosts::a\n"),
        ("file_stem: acme/thermo_b\n", "file_stem: hosts/thermo_b\n    cpp_namespace: hosts::b\n"),
    ];
    let solo = [("file_stem: acme/thermo_b\n", "file_stem: solo/thermo_b\n    cpp_namespace: solo::b\n")];
    let protos = ["acme/a/v1/thermo.proto", "acme/b/v1/thermo.proto"];
    let out = run(
        "two",
        "two_services_two_packages",
        &protos,
        &host,
        ("two_services_two_packages", &["acme/b/v1/thermo.proto"], &solo),
        "two.cc",
    );
    let Some(out) = out else { return };
    assert!(out.contains("cpp services two packages ok"), "{out}");
    println!("{out}");
}
