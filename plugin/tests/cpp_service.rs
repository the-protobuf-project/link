//! The C++ service API (generator.md 12.6): NAME.service.hpp of each role has the ports of its side and the handlers that the model counts;
//! the headers of runtime-cpp's tests/service are the golden files of the case cpp_acme; the headers of each role compile and refuse the
//! operations of the other side; and the two programs of 12.11 of runtime-cpp run over its memory wire with the headers the plugin wrote.
//! Needs clang and the runtime checkout (LINK_RUNTIME_CPP, else ../../runtime-cpp); LINK_E2E_SKIP=1 skips what needs it.

mod support;
use link_gen::generate::model;
use link_gen::model::members::{Member, members};
use link_gen::opts::Role;
use std::path::{Path, PathBuf};
use std::{env, fs};
use support::{Scratch, request_of, s, sh, try_sh};

const ACME: [&str; 2] = ["acme/thermo/v1/thermo.proto", "acme/device/v1/device.proto"];
const STREAM: [&str; 1] = ["acme/stream/v1/stream.proto"];

fn manifest() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
}

fn golden(case: &str) -> PathBuf {
    manifest().join("tests/cases").join(case).join("golden")
}

/// The runtime checkout, or None when LINK_E2E_SKIP=1 says to go without it.
fn runtime() -> Option<PathBuf> {
    let beside = concat!(env!("CARGO_MANIFEST_DIR"), "/../../runtime-cpp");
    let rt = PathBuf::from(env::var("LINK_RUNTIME_CPP").unwrap_or(beside.into()));
    if rt.join(".git").exists() {
        return Some(rt);
    }
    assert!(
        env::var("LINK_E2E_SKIP").is_ok_and(|v| v == "1"),
        "no runtime checkout at {}: set LINK_RUNTIME_CPP or LINK_E2E_SKIP=1",
        rt.display()
    );
    None
}

/// A scratch directory with the runtime at HEAD (include, src, hub, drivers, platforms and tests/service) under rt/.
fn extract(name: &str) -> Option<(PathBuf, Scratch)> {
    let rt = runtime()?;
    let work = env::temp_dir().join(format!("link-cpp-{name}-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(work.join("rt")).unwrap();
    let archive =
        format!("git -C '{}' archive HEAD link/include link/src link/hub link/drivers link/platforms link/tests/service", rt.display());
    sh(&work, "sh", &s(&["-c", &format!("{archive} | tar -x -C '{}'", work.join("rt").display())]));
    // The copies of the generated headers are not used here: the headers of the golden folder are.
    for f in ["acme.table.hpp", "acme/thermo/v1/Thermometer.service.hpp", "acme/device/v1/Device.service.hpp"] {
        fs::remove_file(work.join("rt/link/tests/service").join(f)).unwrap();
    }
    Some((work.clone(), Scratch(work)))
}

/// The members of every service of a case for a role, with the text of its service header.
fn headers(case: &str, protos: &[&str], role: &str) -> Vec<(Vec<Member>, u32, String)> {
    let lock = if case.starts_with("cpp_acme") { ",lock={dir}/link.lock" } else { "" };
    let m = model(&request_of(case, protos, &format!("target=cpp,config={{dir}}/link.yaml{lock},api=service,role={role}"))).unwrap();
    let r = match role {
        "device" => Role::Device,
        "host" => Role::Host,
        _ => Role::Both,
    };
    let g = golden(&format!("{case}{}", if role == "both" { String::new() } else { format!("_{role}") }));
    m.services
        .iter()
        .map(|s| {
            let ms = members(s, r);
            (ms.members, ms.handlers_needed, fs::read_to_string(g.join(format!("{}.service.hpp", s.file_stem))).unwrap())
        })
        .collect()
}

#[test]
fn the_header_of_a_role_has_the_ports_of_its_side_and_the_handlers_of_the_model() {
    for (case, protos) in [("cpp_acme", &ACME[..]), ("cpp_stream", &STREAM[..])] {
        for role in ["both", "device", "host"] {
            for (ms, handlers, text) in headers(case, protos, role) {
                for m in &ms {
                    let both = role == "both";
                    let port = if both {
                        m.port()
                            .replace("Publisher", "Port")
                            .replace("Subscriber", "Port")
                            .replace("Caller", "Port")
                            .replace("Callee", "Port")
                    } else {
                        m.port()
                    };
                    let line = format!("tpp::link::{port}<");
                    let at = text
                        .find(&format!("> {}() const", m.proto_name))
                        .unwrap_or_else(|| panic!("{case} {role}: no accessor {}", m.proto_name));
                    assert!(text[..at].rsplit('\n').next().unwrap().contains(&line), "{case} {role}: {} is a {port}", m.proto_name);
                }
                assert!(text.contains(&format!("kHandlersNeeded = {handlers};")), "{case} {role}: kHandlersNeeded");
                let n = ms.iter().filter(|m| m.handlers > 0).count();
                assert!(text.contains(&format!("std::array<std::uint32_t, {n}> kHandled{{")), "{case} {role}: kHandled has {n} ids");
                let other: &[&str] = match role {
                    "device" => &["Caller<", "TopicSubscriber<"],
                    "host" => &["Callee<", "TopicPublisher<"],
                    _ => &["Caller<", "Callee<", "TopicPublisher<", "TopicSubscriber<"],
                };
                assert!(other.iter().all(|o| !text.contains(o)), "{case} {role}: only ports of its side");
            }
        }
    }
}

#[test]
fn the_service_headers_of_the_runtime_tests_are_the_golden_files() {
    let Some(rt) = runtime() else { return };
    for (from, to) in [
        ("acme.table.hpp", "acme.table.hpp"),
        ("acme/thermo/v1/Thermometer.service.hpp", "acme/thermo/v1/Thermometer.service.hpp"),
        ("acme/device/v1/Device.service.hpp", "acme/device/v1/Device.service.hpp"),
    ] {
        let copy = sh(&rt, "git", &s(&["show", &format!("HEAD:link/tests/service/{to}")]));
        assert_eq!(
            copy,
            fs::read_to_string(golden("cpp_acme").join(from)).unwrap(),
            "{to} of runtime-cpp is not the golden file of cpp_acme"
        );
    }
}

/// The flags of every C++ file here.
fn cxx(rt: &Path, headers: &Path, extra: &[&str]) -> Vec<String> {
    let mut a = s(&["-std=c++20", "-Wall", "-Wextra", "-Wpedantic", "-Werror", "-fno-exceptions", "-fno-rtti"]);
    a.extend(s(extra));
    for d in [
        headers.to_path_buf(),
        rt.join("link/include"),
        rt.join("link/tests/service"),
        rt.to_path_buf(),
        rt.join("link/platforms/boards/host"),
    ] {
        a.extend(["-I".to_string(), d.display().to_string()]);
    }
    a
}

#[test]
fn each_role_compiles_its_operations_and_refuses_the_operations_of_the_other_side() {
    let Some((work, _g)) = extract("roles") else { return };
    let src = manifest().join("tests/e2e/cpp_service/roles.cc");
    for (case, role) in [("cpp_acme", "BOTH"), ("cpp_acme_device", "DEVICE"), ("cpp_acme_host", "HOST")] {
        let mut a = cxx(&work.join("rt"), &golden(case), &[&format!("-DROLE_{role}=1"), "-fsyntax-only"]);
        a.push(src.display().to_string());
        sh(&work, "clang++", &a);
    }
}

/// Compiles the C sources of the runtime that the memory driver needs; returns the objects.
fn objects(work: &Path) -> Vec<String> {
    let rt = work.join("rt");
    let list = sh(
        work,
        "sh",
        &s(&[
            "-c",
            "cd rt && find link/src link/hub link/drivers/conn link/drivers/shared link/drivers/memory link/platforms/boards/host link/platforms/os/posix -name '*.c' | sort",
        ]),
    );
    let mut objs = vec![];
    for (n, c) in list.lines().enumerate() {
        let o = work.join(format!("c{n}.o")).display().to_string();
        let mut a = s(&["-std=c11", "-O0", "-c", "-DTPP_LINK_COUNTERS=1"]);
        for d in ["link/include", "link/src", "link/hub", "", "link/platforms/boards/host", "link/platforms/os/posix"] {
            a.extend(["-I".to_string(), rt.join(d).display().to_string()]);
        }
        a.extend([rt.join(c).display().to_string(), "-o".into(), o.clone()]);
        sh(work, "clang", &a);
        objs.push(o);
    }
    objs
}

#[test]
fn the_two_programs_of_12_11_run_with_the_headers_the_plugin_wrote() {
    let Some((work, _g)) = extract("run") else { return };
    let mut objs = objects(&work);
    let exe = work.join("programs").display().to_string();
    let mut a = cxx(&work.join("rt"), &golden("cpp_acme"), &["-DTPP_LINK_COUNTERS=1"]);
    a.push(manifest().join("tests/e2e/cpp_service/main.cc").display().to_string());
    a.append(&mut objs);
    a.extend(["-pthread".into(), "-o".into(), exe.clone()]);
    sh(&work, "clang++", &a);
    let out = try_sh(&work, &exe, &[]).unwrap_or_else(|e| panic!("{e}"));
    assert!(out.contains("cpp service e2e ok"), "{out}");
    println!("{out}");
}
