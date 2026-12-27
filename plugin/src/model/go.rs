//! Go names of a run (generator.md 12.15): package, directory and name of each service and of the table unit, the Go type of each
//! payload message, and the checks only the go target needs. Nothing here runs unless the target go is on.

use super::clash::{Written as W, refuse};
use super::{Item, Model, Service};
use crate::config::Config;
use crate::emit::size_msgs;
use crate::names::{rest, snake};
use crate::names_go::{go_camel, go_type_name, is_go_keyword, package_name, split};
use crate::opts::Opts;
use crate::request::Request;
use std::collections::{BTreeMap, BTreeSet};

/// The Go type of a payload message: where protoc-gen-go wrote it.
#[derive(Clone, Debug)]
pub struct GoType {
    /// The go_package value of its file: the import path, and after a semicolon the package name.
    pub spec: String,
    /// The type name: the message name below its package, nested names joined by underscores.
    pub name: String,
}

/// The member of the service object for an item: the proto name in exported spelling.
pub fn member(i: &Item) -> String {
    go_camel(&i.proto_name)
}

/// The type of the port of an item: the service name and the member.
pub fn port(s: &Service, i: &Item) -> String {
    format!("{}{}", s.go_name, member(i))
}

/// The output path of a service: its directory, then the snake case of its name and .link.go.
pub fn path(s: &Service) -> String {
    format!("{}/{}.link.go", s.go_package, snake(&s.go_name))
}

/// The names that a service writes at the top of its package: the type, the factory, and for each item the port and its constants.
pub fn package_names(s: &Service) -> Vec<String> {
    let mut v = vec![s.go_name.clone(), format!("Use{}", s.go_name)];
    for i in &s.items {
        let p = port(s, i);
        let last = if i.kind == "topic" { "Acknowledged" } else { "Deadline" };
        v.extend([format!("{p}ID"), format!("{p}Channel"), format!("{p}{last}"), p]);
    }
    v
}

/// The names of the table unit at the top of its package.
pub const TABLE_NAMES: [&str; 9] =
    ["NamesCount", "NamesDigests", "SchemaDigest", "ChannelsNeeded", "MaxMessage", "StreamWindowNeeded", "Retired", "Config", "Check"];

fn bad_package(who: &str, pkg: &str, key: &str) -> Option<String> {
    let bad = pkg.is_empty() || pkg == "_" || is_go_keyword(pkg);
    bad.then(|| {
        format!("{who}: go: \"{pkg}\" cannot be a package name; set {key} in link.yaml (a directory, then \";name\" for the package name)")
    })
}

/// Sets the Go names of every service and the table unit, finds the Go type of every payload and checks them; every error names a service.
pub fn finish(m: &mut Model, req: &Request, cfg: &Config, opts: &Opts) -> Result<(), Vec<String>> {
    if !opts.targets.iter().any(|t| t == "go") {
        return Ok(());
    }
    let mut errs = vec![];
    for s in &mut m.services {
        let rule = cfg.service(&s.full_name);
        let default = if s.package.is_empty() { "link".to_string() } else { format!("{}/link", s.package.replace('.', "/")) };
        let spec = rule.and_then(|r| r.go_package.clone()).unwrap_or(default);
        (s.go_package, s.go_pkg) = (split(&spec).0.to_string(), package_name(&spec));
        s.go_name = rule.and_then(|r| r.go_name.clone()).unwrap_or_else(|| go_camel(&s.proto_name));
        errs.extend(bad_package(&s.full_name, &s.go_pkg, "services[].go_package"));
    }
    errs.extend(bad_package("the table unit", &m.table.go_pkg, "table.go_package"));
    let mut lacking = BTreeSet::new();
    let mut types = BTreeMap::new();
    for s in &m.services {
        for msg in size_msgs(s) {
            let own = req.files.iter().find(|f| f.name == msg.file).map(|f| f.go_package.as_str()).unwrap_or("");
            let key = cfg.go_packages.iter().find(|(f, _, _)| *f == msg.file).map(|(_, v, _)| v.as_str());
            match (own, key) {
                ("", None) => {
                    lacking.insert(msg.file.clone());
                }
                (o, k) => {
                    let spec = if o.is_empty() { k.unwrap_or_default() } else { o };
                    types.insert(
                        msg.full_name.clone(),
                        GoType { spec: spec.to_string(), name: go_type_name(rest(&msg.full_name, &msg.package)) },
                    );
                }
            }
        }
    }
    errs.extend(lacking.iter().map(|f| format!("{f}: go: the payload types of this file have no Go package; set option go_package in the proto, or go_packages in link.yaml (\"{f}\": \"example.com/gen/pkg;name\")")));
    for (f, _, line) in &cfg.go_packages {
        if req.files.iter().any(|x| x.name == *f && !x.go_package.is_empty()) {
            m.warnings.push(format!("link.yaml line {line}: go_packages names {f}, which has option go_package: the option is used"));
        }
    }
    m.go_types = types;
    errs.extend(clashes(m));
    if errs.is_empty() { Ok(()) } else { Err(errs) }
}

/// Two members that write one name, two services that write one name of a package, and the table unit against both.
fn clashes(m: &Model) -> Vec<String> {
    let mut errs = vec![];
    for s in &m.services {
        let mut seen = BTreeSet::new();
        let mut names = vec![];
        for i in &s.items {
            names.push(W::method(&s.full_name, i, member(i), "member", "the member"));
            if seen.insert(member(i)) {
                let p = port(s, i);
                names.push(W::method(&s.go_package, i, format!("{p}ID"), "constant", "the id constant"));
                names.push(W::method(&s.go_package, i, p, "type", "the port type"));
            }
        }
        errs.extend(refuse("Go", &names, false, "rename the method in the proto"));
    }
    let mut owner: BTreeMap<(String, String), String> = BTreeMap::new();
    let mut pkgs: BTreeMap<String, (String, String)> = BTreeMap::new();
    let mut told = BTreeSet::new();
    let entries = m.services.iter().map(|s| {
        (s.full_name.clone(), s.go_package.clone(), s.go_pkg.clone(), package_names(s), "services[].go_package or services[].go_name")
    });
    let table = (
        "the table unit".to_string(),
        m.table.go_package.clone(),
        m.table.go_pkg.clone(),
        TABLE_NAMES.map(String::from).to_vec(),
        "table.go_package or services[].go_package",
    );
    for (who, dir, pkg, names, fix) in entries.chain([table]) {
        if let Some((o, p)) = pkgs.get(&dir).filter(|(_, p)| *p != pkg) {
            errs.push(format!("{o} and {who}: both write the directory {dir}, with the package names {p} and {pkg}; set the same package name after the semicolon of go_package, or another directory, in link.yaml"));
        }
        pkgs.entry(dir.clone()).or_insert((who.clone(), pkg.clone()));
        for n in names {
            match owner.get(&(dir.clone(), n.clone())) {
                Some(o) if *o != who && told.insert((o.clone(), who.clone())) => {
                    errs.push(format!("{o} and {who}: both write the Go name {n} in the package {dir}; set {fix} in link.yaml"));
                }
                Some(_) => {}
                None => {
                    owner.insert((dir.clone(), n), who.clone());
                }
            }
        }
    }
    errs
}
