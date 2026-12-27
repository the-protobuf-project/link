//! The checks on the set of services of a run (generator.md 12.13.4): output that would clash, and services that would
//! disappear from the lock without a word. The texts are exact; the names in them are those of the document's examples.

use super::{Item, Service};
use crate::config::Config;
use crate::lock::Entry;
use crate::names::short;
use crate::opts::{Api, Opts};
use crate::request::Request;
use std::collections::BTreeMap;

fn on(opts: &Opts, targets: &[&str]) -> bool {
    opts.targets.iter().any(|t| targets.contains(&t.as_str()))
}

/// The names a service declares in its C++ namespace that no other service of the namespace may declare: the constant of each
/// item (and its deadline, or its id for a stream) and the size of each payload message. The constants of the whole link
/// (kTableSize and the others) are not in the list: the table unit holds them (12.13.2).
fn cpp_constants(items: &[&Item]) -> Vec<String> {
    let mut v = vec![];
    for i in items {
        let n = &i.proto_name;
        match (i.kind.as_str(), i.streams()) {
            ("topic", _) => v.push(format!("k{n}")),
            (_, true) => v.push(format!("k{n}Id")),
            _ => v.extend([format!("k{n}"), format!("k{n}Deadline")]),
        }
        for r in [Some(&i.input), (i.kind != "topic").then_some(&i.output)].into_iter().flatten() {
            let size = format!("k{}MaxSize", short(&r.full_name, &r.package));
            if r.full_name != "google.protobuf.Empty" && !v.contains(&size) {
                v.push(size);
            }
        }
    }
    v
}

/// The errors of a service whose C prefix is the C prefix of the table unit (the table unit has the same check against every
/// service, generator.md 12.13.4): under api=service with the target c. The Kotlin file of the table unit is checked in model/kotlin.rs.
fn table_clashes(svcs: &[Service], cfg: &Config, opts: &Opts) -> Vec<String> {
    if opts.api != Api::Service || !on(opts, &["c"]) {
        return vec![];
    }
    let name = cfg.table.name.clone().unwrap_or_else(|| "link".into());
    let prefix = cfg.table.c_prefix.clone().unwrap_or(format!("{name}_table"));
    let fix = "set services[].c_prefix for the service, or table.c_prefix, in link.yaml";
    let mut errs = vec![];
    for s in svcs {
        let who = format!("{} and the table unit", s.full_name);
        if s.c_prefix == prefix {
            errs.push(format!("{who}: both have the C prefix {prefix}; {fix}"));
        } else if s.c_prefix.to_uppercase() == prefix.to_uppercase() {
            let (ps, mac) = (&s.c_prefix, prefix.to_uppercase());
            errs.push(format!("{who}: the C prefixes {ps} and {prefix} give the same macro prefix {mac}; {fix}"));
        }
    }
    errs
}

/// The errors of two services whose output would clash, for each pair in the order of the model; items holds the live items of
/// each service, in the same order. A check runs only when a target that writes the clashing output is on; the Kotlin files are
/// checked in model/kotlin.rs.
pub fn clashes(svcs: &[Service], items: &[Vec<&Item>], cfg: &Config, opts: &Opts) -> Vec<String> {
    let mut errs = table_clashes(svcs, cfg, opts);
    for (n, b) in svcs.iter().enumerate() {
        for (m, a) in svcs[..n].iter().enumerate() {
            let who = format!("{} and {}", a.full_name, b.full_name);
            let fix = |key: &str| format!("set services[].{key} for one of them in link.yaml");
            if on(opts, &["c"]) && a.c_prefix == b.c_prefix {
                errs.push(format!("{who}: both have the C prefix {}; {}", a.c_prefix, fix("c_prefix")));
            } else if on(opts, &["c"]) && a.c_prefix.to_uppercase() == b.c_prefix.to_uppercase() {
                let (pa, pb, mac) = (&a.c_prefix, &b.c_prefix, a.c_prefix.to_uppercase());
                errs.push(format!("{who}: the C prefixes {pa} and {pb} give the same macro prefix {mac}; {}", fix("c_prefix")));
            }
            if on(opts, &["c", "cpp"]) && a.file_stem == b.file_stem {
                let s = &a.file_stem;
                errs.push(format!("{who}: both would write the files {s}.link.h, {s}.link.c and {s}.link.hpp; {}", fix("file_stem")));
            }
            if on(opts, &["cpp"]) && a.cpp_namespace == b.cpp_namespace {
                let (ca, cb) = (cpp_constants(&items[m]), cpp_constants(&items[n]));
                if let Some(k) = ca.iter().find(|k| cb.contains(k)) {
                    errs.push(format!("{who}: both write {k} in the C++ namespace {}; {}", a.cpp_namespace, fix("cpp_namespace")));
                }
            }
        }
    }
    errs
}

/// The service of a lock entry: its name without the last dot segment.
fn service_of(name: &str) -> &str {
    name.rsplit_once('.').map_or("", |(s, _)| s)
}

fn ids(v: &[u32]) -> String {
    v.iter().map(u32::to_string).collect::<Vec<_>>().join(", ")
}

/// The file of a service that the request holds but does not generate, if any.
fn imported_only<'a>(req: &'a Request, service: &str) -> Option<&'a str> {
    let found = req.files.iter().flat_map(|f| &f.services).find(|s| format!("{}.{}", s.package, s.name) == service)?;
    (!req.to_generate.contains(&found.file)).then_some(found.file.as_str())
}

/// The errors and the warnings about services that leave the lock. live names the services that have a live method in this run;
/// old is the lock as committed, new the lock this run computes.
pub fn removals(req: &Request, cfg: &Config, live: &[&str], old: &[Entry], new: &[Entry]) -> (Vec<String>, Vec<String>) {
    let (mut errs, mut warns) = (vec![], vec![]);
    let mut was: BTreeMap<&str, Vec<u32>> = BTreeMap::new();
    for e in old.iter().filter(|e| !e.removed) {
        was.entry(service_of(&e.name)).or_default().push(e.id);
    }
    for (s, v) in &was {
        let kept = new.iter().any(|e| !e.removed && service_of(&e.name) == *s);
        if kept || cfg.removed.iter().any(|r| r.name == *s) {
            continue;
        }
        let ids = ids(v);
        errs.push(match imported_only(req, s) {
            Some(file) => format!(
                "{s}: link.lock has live entries of this service ({ids}), but its file {file} is only imported in this run. Generate it too: a library proto is a file to generate, not only an import."
            ),
            None => format!(
                "{s}: every live entry of this service in link.lock ({ids}) would be marked removed. If the service is gone on purpose, name it in removed_services in link.yaml. If this run covers only some of the protos of the application, generate all of them in one run."
            ),
        });
    }
    for r in &cfg.removed {
        if live.contains(&r.name.as_str()) {
            errs.push(format!("link.yaml line {}: removed_services names {}, which still has live methods in this run", r.line, r.name));
        } else if !was.contains_key(r.name.as_str()) {
            warns.push(format!("link.yaml line {}: removed_services names {}, which has no live entry in link.lock", r.line, r.name));
        }
    }
    (errs, warns)
}
