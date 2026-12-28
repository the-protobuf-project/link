//! Rust names of a run (generator.md 12.16): directory, name and file of each service and of the table unit, the Rust path of each
//! payload message, and the checks only the rust target needs. Nothing here runs unless the target rust is on.

use super::clash::{Written as W, refuse};
use super::{Item, Model, Service};
use crate::config::Config;
use crate::emit::size_msgs;
use crate::model::MessageRef;
use crate::names::rest;
use crate::names_rust::{constant, field_name, is_type_name, snake, type_name, upper_camel, well_known};
use crate::opts::Opts;
use std::collections::{BTreeMap, BTreeSet};

/// The Rust path of a payload message: what a `use` of the file names, or the type itself for a primitive or the unit type.
#[derive(Clone, Debug)]
pub struct RustType {
    /// The path of a `use`, with the type name last; empty for a type that is written in place (`()`, `bool`, `String`).
    pub path: String,
    /// The type name, or the type in place when the path is empty.
    pub name: String,
}

/// The names of the Rust output of a service.
#[derive(Clone, Debug, Default)]
pub struct RustService {
    /// The directory of the file below the output root; empty for the root.
    pub dir: String,
    /// The name of the service type.
    pub name: String,
    /// The Rust type of each payload message of the service, by proto full name.
    pub types: BTreeMap<String, RustType>,
}

/// A directory and a file name as a path.
pub fn join(dir: &str, file: &str) -> String {
    if dir.is_empty() { file.to_string() } else { format!("{dir}/{file}") }
}

/// The member of the service object for an item: the proto name as prost-build writes a field.
pub fn member(i: &Item) -> String {
    field_name(&i.proto_name)
}

/// The type of the port of an item: the service name and the upper camel case of the method.
pub fn port(s: &Service, i: &Item) -> String {
    format!("{}{}", s.rust.name, upper_camel(&i.proto_name))
}

/// The prefix of the constants of an item: the snake case of the method in upper case.
pub fn prefix(i: &Item) -> String {
    constant(&i.proto_name)
}

/// The output path of a service: its directory, then the snake case of its name and _link.rs.
pub fn path(s: &Service) -> String {
    join(&s.rust.dir, &format!("{}_link.rs", snake(&s.rust.name)))
}

/// The names that a service writes at the top of its file: the type, and for each item the port and its constants.
pub fn file_names(s: &Service) -> Vec<String> {
    let mut v = vec![s.rust.name.clone()];
    for i in &s.items {
        let (p, last) = (prefix(i), if i.kind == "topic" { ["ACKNOWLEDGED", "TOPIC"] } else { ["DEADLINE", "METHOD"] });
        v.extend([port(s, i), format!("{p}_ID"), format!("{p}_CHANNEL"), format!("{p}_{}", last[0]), format!("{p}_{}", last[1])]);
    }
    v
}

fn resolve(cfg: &Config, root: &str, m: &MessageRef) -> Result<RustType, String> {
    let parts: Vec<&str> = rest(&m.full_name, &m.package).split('.').collect();
    let (last, outer) = parts.split_last().unwrap_or((&"", &[]));
    let (name, mods) = (type_name(last), outer.iter().map(|p| field_name(p)).collect::<Vec<_>>());
    let pkg: Vec<String> = m.package.split('.').filter(|p| !p.is_empty()).map(field_name).collect();
    if name.is_empty() || mods.iter().chain(&pkg).any(String::is_empty) {
        return Err(format!("{}: rust: the message cannot be named", m.full_name));
    }
    let mapped = cfg.rust_paths.iter().find(|(p, _, _)| *p == m.package).map(|(_, v, _)| v.clone());
    if let (None, "google.protobuf", true) = (&mapped, m.package.as_str(), mods.is_empty())
        && let Some(w) = well_known(last)
    {
        return Ok(if w.starts_with("::") { RustType { path: w, name } } else { RustType { path: String::new(), name: w } });
    }
    let module = mapped.unwrap_or_else(|| std::iter::once(root.to_string()).chain(pkg).collect::<Vec<_>>().join("::"));
    let path = std::iter::once(module).chain(mods).chain([name.clone()]).collect::<Vec<_>>().join("::");
    Ok(RustType { path, name })
}

/// Sets the Rust names of every service and finds the Rust type of every payload; every error names a service or a message.
pub fn finish(m: &mut Model, cfg: &Config, opts: &Opts) -> Result<(), Vec<String>> {
    if !opts.targets.iter().any(|t| t == "rust") {
        return Ok(());
    }
    let (mut errs, root) = (vec![], cfg.rust_crate.clone().unwrap_or("crate".into()));
    let mut owner: BTreeMap<String, String> = BTreeMap::new();
    for s in &mut m.services {
        let rule = cfg.service(&s.full_name);
        s.rust.dir = rule.and_then(|r| r.rust_dir.clone()).unwrap_or_else(|| s.package.replace('.', "/"));
        s.rust.name = rule.and_then(|r| r.rust_name.clone()).unwrap_or_else(|| type_name(&s.proto_name));
        if !is_type_name(&s.rust.name) {
            errs.push(format!(
                "{}: rust: \"{}\" cannot be the service type; set services[].rust_name in link.yaml",
                s.full_name, s.rust.name
            ));
        }
        let mut types = BTreeMap::new();
        for msg in size_msgs(s) {
            match resolve(cfg, &root, msg) {
                Ok(t) => {
                    types.insert(msg.full_name.clone(), t);
                }
                Err(e) => errs.push(e),
            }
        }
        s.rust.types = types;
        for (full, t) in &s.rust.types {
            let other = owner.insert(t.path.clone(), full.clone()).filter(|o| o != full && !t.path.is_empty());
            errs.extend(other.map(|o| {
                let (module, ty) = t.path.rsplit_once("::").unwrap_or(("", &t.path));
                format!("{o} and {full}: both are the Rust type {ty} of the module {module}; rename one of the messages in the proto, or name one of the packages in rust_paths in link.yaml")
            }));
        }
    }
    errs.extend(clashes(m));
    if errs.is_empty() { Ok(()) } else { Err(errs) }
}

/// Two members that write one name, and two services (or a service and the table unit) that write one file.
fn clashes(m: &Model) -> Vec<String> {
    let mut errs = vec![];
    for s in &m.services {
        let mut names = vec![W::plugin(&s.full_name, s.rust.name.clone(), "type", "the service type")];
        let mut seen = BTreeSet::new();
        for i in &s.items {
            names.push(W::method(&s.full_name, i, member(i), "member", "the member"));
            let (p, last) = (prefix(i), if i.kind == "topic" { ["ACKNOWLEDGED", "TOPIC"] } else { ["DEADLINE", "METHOD"] });
            if seen.insert(member(i)) {
                names.push(W::method(&s.full_name, i, port(s, i), "type", "the port type"));
                names.extend(
                    [format!("{p}_ID"), format!("{p}_CHANNEL"), format!("{p}_{}", last[0]), format!("{p}_{}", last[1])]
                        .map(|n| W::method(&s.full_name, i, n, "constant", "a constant")),
                );
            }
        }
        errs.extend(refuse("Rust", &names, false, "rename the method in the proto, or set services[].rust_name in link.yaml"));
    }
    let mut files: BTreeMap<String, String> = BTreeMap::new();
    let table = ("the table unit".to_string(), m.table_rust_path(), "table.rust_dir or services[].rust_dir");
    for (who, file, fix) in
        m.services.iter().map(|s| (s.full_name.clone(), path(s), "services[].rust_dir or services[].rust_name")).chain([table])
    {
        if let Some(o) = files.insert(file.clone(), who.clone()) {
            errs.push(format!("{o} and {who}: both write the file {file}; set {fix} in link.yaml"));
        }
    }
    errs
}
