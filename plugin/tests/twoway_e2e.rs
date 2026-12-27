//! End to end of the generated C service for calls in both directions (generator.md 12.7, spec.md 6.7 and 7.4): the case twoway generated for role=device and role=host,
//! built with the runtime and run over the in-memory wire (tests/e2e/twoway). Both sides call on one channel in the same turn, so each reply is refused with WOULD_BLOCK at
//! first: the service keeps it and sends it later. The device is built twice, with the default number of slots and with three (two issued calls and one kept reply), to see
//! the reply function return WOULD_BLOCK when no slot is free. A kept reply is dropped when its call is cancelled, expires or the session is lost.

use std::path::PathBuf;
use std::{env, fs};

mod support;
use support::service::{cc_with, generate, runtime_objects};
use support::{Scratch, runtime_snapshot, sh};

const PROTOS: [&str; 1] = ["acme/twoway/v1/twoway.proto"];

#[test]
fn two_sides_that_call_in_one_turn_both_end_ok_and_a_kept_reply_is_dropped_with_its_call() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let work = env::temp_dir().join(format!("link-twoway-e2e-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(&work).unwrap();
    let _guard = Scratch(work.clone());
    let Some(snap) = runtime_snapshot("twoway e2e", &work) else { return };
    let case = manifest.join("tests/cases/twoway");
    let (dev, host) = (work.join("gen_device"), work.join("gen_host"));
    let (e2e, pump, wire, rt) =
        (manifest.join("tests/e2e/twoway"), manifest.join("tests/e2e/pump"), manifest.join("tests/e2e/service"), snap.join("src"));
    let yaml = fs::read_to_string(case.join("link.yaml")).unwrap();
    fs::write(
        work.join("host.yaml"),
        yaml.replace("c_prefix: relay_link\n", "c_prefix: h_relay_link\n") + "table:\n  name: htab\n  c_prefix: h_table\n",
    )
    .unwrap();
    generate(&case, &case.join("link.yaml"), "device", &PROTOS, &dev);
    generate(&case, &work.join("host.yaml"), "host", &PROTOS, &host);

    let base = runtime_objects(&work, &snap);
    let compile =
        |src: PathBuf, dir: &PathBuf, name: &str, flags: &[&str]| cc_with(&work, &src, &[dir, &rt, &e2e, &pump, &wire], name, flags);
    let main = compile(e2e.join("main.c"), &dev, "main", &[]);
    let hosts: Vec<String> =
        [(host.join("acme/twoway/v1/twoway.service.c"), "h_svc"), (host.join("htab.table.c"), "h_tab"), (e2e.join("host.c"), "h_side")]
            .into_iter()
            .map(|(src, name)| compile(src, &host, name, &[]))
            .collect();
    for (mode, flags) in [("plenty", vec![]), ("tight", vec!["-DRELAY_LINK_SLOTS=3u"])] {
        let mut objs = base.clone();
        objs.extend(hosts.iter().cloned());
        objs.push(main.clone());
        for (src, name) in
            [(dev.join("acme/twoway/v1/twoway.service.c"), "d_svc"), (dev.join("link.table.c"), "d_tab"), (e2e.join("device.c"), "d_side")]
        {
            objs.push(compile(src, &dev, &format!("{name}_{mode}"), &flags));
        }
        let exe = work.join(format!("twoway_{mode}")).display().to_string();
        let mut link = objs;
        link.extend(["-o".into(), exe.clone()]);
        sh(&work, "clang", &link);
        let out = sh(&work, &exe, &[mode.to_string()]);
        assert!(out.contains(&format!("twoway e2e ok ({mode})")), "{mode}: {out}");
        println!("{out}");
    }
}
