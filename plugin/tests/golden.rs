//! Golden tests: each case under tests/cases is run through protoc with this plugin and compared with its golden/ tree.
//! A failing case has golden/error.txt (protoc's stderr) and no other file. LINK_UPDATE=1 rewrites the goldens.

use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

fn root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests")
}

fn files(dir: &Path, base: &Path, out: &mut Vec<PathBuf>) {
    let Ok(rd) = fs::read_dir(dir) else { return };
    for e in rd.flatten() {
        let p = e.path();
        if p.is_dir() { files(&p, base, out) } else { out.push(p.strip_prefix(base).unwrap().to_path_buf()) }
    }
    out.sort();
}

/// Runs protoc on a case into a fresh directory; returns (success, stderr, output directory). A successful run that
/// printed warnings leaves them in stderr.txt of the output, so the golden holds them too.
fn run(case: &str, tag: &str) -> (bool, String, PathBuf) {
    let dir = root().join("cases").join(case);
    let out = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("{case}-{tag}"));
    let _ = fs::remove_dir_all(&out);
    fs::create_dir_all(&out).unwrap();
    let params = fs::read_to_string(dir.join("params")).unwrap().trim().to_string();
    let mut protos = vec![];
    files(&dir.join("proto"), &dir.join("proto"), &mut protos);
    let protoc = env::var("PROTOC").unwrap_or("/opt/homebrew/bin/protoc".into());
    let r = Command::new(protoc)
        .current_dir(&dir)
        .arg(format!("--plugin=protoc-gen-link={}", env!("CARGO_BIN_EXE_protoc-gen-link")))
        .args(["-I", "proto", "-I"])
        .arg(root().join("common"))
        .args(if dir.join("lib").is_dir() { vec!["-I", "lib"] } else { vec![] })
        .arg(format!("--link_out={}", out.display()))
        .arg(format!("--link_opt={params}"))
        .args(protos)
        .output()
        .expect("protoc runs");
    // protoc's own warnings (file.proto:3:1: warning: ...) are dropped; the plugin's warnings stay.
    let err: String = String::from_utf8_lossy(&r.stderr)
        .lines()
        .filter(|l| !(l.contains("warning") && l.contains(".proto:")))
        .collect::<Vec<_>>()
        .join("\n");
    if r.status.success() && !err.is_empty() {
        fs::write(out.join("stderr.txt"), format!("{err}\n")).unwrap();
    }
    (r.status.success(), err, out)
}

fn check(case: &str) {
    let golden = root().join("cases").join(case).join("golden");
    let (ok, err, out) = run(case, "a");
    let (ok2, err2, out2) = run(case, "b");
    assert_eq!((ok, &err), (ok2, &err2), "{case}: two runs differ");
    let mut got = vec![];
    files(&out, &out, &mut got);
    let mut got2 = vec![];
    files(&out2, &out2, &mut got2);
    assert_eq!(got, got2, "{case}: file lists differ between runs");
    for f in &got {
        assert_eq!(fs::read(out.join(f)).unwrap(), fs::read(out2.join(f)).unwrap(), "{case}: {} differs between runs", f.display());
    }
    if env::var("LINK_UPDATE").is_ok() {
        let _ = fs::remove_dir_all(&golden);
        fs::create_dir_all(&golden).unwrap();
        if ok {
            for f in &got {
                fs::create_dir_all(golden.join(f).parent().unwrap()).unwrap();
                fs::copy(out.join(f), golden.join(f)).unwrap();
            }
        } else {
            fs::write(golden.join("error.txt"), format!("{err}\n")).unwrap();
        }
        return;
    }
    let mut want = vec![];
    files(&golden, &golden, &mut want);
    if !ok {
        assert_eq!(want, [PathBuf::from("error.txt")], "{case}: protoc failed with: {err}");
        assert_eq!(format!("{err}\n"), fs::read_to_string(golden.join("error.txt")).unwrap(), "{case}: error text");
        return;
    }
    assert!(got.contains(&PathBuf::from("link.lock")) || case.contains("check"), "{case}: no lock written");
    assert_eq!(got, want, "{case}: set of output files");
    for f in &want {
        let (a, b) = (fs::read_to_string(out.join(f)).unwrap(), fs::read_to_string(golden.join(f)).unwrap());
        assert_eq!(a, b, "{case}: {} differs from golden", f.display());
    }
}

macro_rules! cases {
    ($($name:ident),*) => { $( #[test] fn $name() { check(stringify!($name)); } )* };
}

cases!(thermometer, thermometer_facts, facts_bad, facts_partial, removed, rename, bounds, unbounded, oversized, lock_edited, lock_stale);
cases!(kotlin_names, kotlin_keyword);
cases!(empty_msgs, empty_warn, empty_topic_rule, empty_call_rule, empty_glob);
cases!(ed2023_presence, ed2023_enums, ed2023_delimited, ed2023_delimited_file, ed2023_oneof, ed2023_equal, proto3_equal, ed2023_error);
cases!(ed2024_visibility, ed2024_features);
cases!(stream_shapes, stream_errors);
cases!(stream_service, stream_service_device, stream_service_host, stream_lint, twoway);
cases!(kotlin_acked);
cases!(kotlin_acme, kotlin_acme_device, kotlin_acme_host, kotlin_stream, kotlin_stream_device, kotlin_stream_host);
cases!(topic_reply_message, topic_reply_error);
cases!(starter, nanopb_options, starter_nanopb);
cases!(updates, updates_device, updates_host, updates_nanopb);
cases!(starter_updates, starter_updates_device, starter_updates_host, starter_updates_nanopb);
cases!(kotlin_starter_updates_device, kotlin_starter_updates_host);
cases!(go_starter_updates, go_starter_updates_device, go_starter_updates_host);
cases!(rust_starter_updates, rust_starter_updates_device, rust_starter_updates_host);
cases!(bench, bench_device, bench_host, bench_nanopb, kotlin_bench_device, kotlin_bench_host);
cases!(go_bench, go_bench_device, go_bench_host, rust_bench, rust_bench_device, rust_bench_host);
cases!(go_updates, go_updates_device, go_updates_host, rust_updates, rust_updates_device, rust_updates_host);
cases!(two_services_one_package, two_services_two_packages);
cases!(starter_device, starter_host, two_services_one_package_device, two_services_one_package_host);
cases!(two_services_two_packages_device, two_services_two_packages_host);
cases!(subset_run, subset_run_check, imported_only, removed_service_ok, removed_service_live);
cases!(clash_names, clash_macro, clash_cpp);
cases!(clash_c_methods, clash_c_reserved, clash_table_c, clash_table_cpp, clash_constants, clash_cpp_members);
cases!(go_starter, go_starter_device, go_starter_host, go_stream, go_acme, go_two_packages, go_acked);
cases!(go_topics);
cases!(go_no_package, go_keyword_package, go_table_clash, go_package_clash, go_names_clash);
cases!(
    rust_starter,
    rust_starter_device,
    rust_starter_host,
    rust_stream,
    rust_acme,
    rust_two_packages,
    rust_acked,
    rust_topics,
    rust_paths
);
cases!(rust_names_clash, rust_package_clash, rust_bad_paths, rust_payload_clash);
cases!(
    swift_stream,
    swift_starter_host,
    swift_starter_device,
    swift_topics,
    swift_two_services,
    swift_starter_updates_host,
    swift_keyword,
    swift_bench_host,
    swift_names_clash
);
cases!(cpp_acme, cpp_acme_device, cpp_acme_host, cpp_stream, cpp_stream_device, cpp_stream_host, cpp_member_clash);
