//! The values of the whole link, one for the run (generator.md 3 and 12.13.2): what the table unit writes, whatever the number
//! of services.

use super::members::members;
use super::{Model, Service};
use crate::config::Config;
use crate::digest::Digest;
use crate::lock::Entry;
use crate::opts::Opts;

/// The per-link values of a run. A service never writes these; the table unit does.
#[derive(Clone, Debug)]
pub struct Table {
    /// The name of the table unit: table.name of link.yaml, default link.
    pub name: String,
    /// C prefix of the table unit: table.c_prefix, default NAME_table. Its upper case is the prefix of the macros.
    pub c_prefix: String,
    /// C++ namespace of the table unit: table.cpp_namespace, default NAME_table.
    pub cpp_namespace: String,
    /// Kotlin package of the table unit: table.kotlin_package, default NAME.
    pub kotlin_package: String,
    /// Kotlin object and file name: table.kotlin_name, default the upper camel case of NAME plus Table.
    pub kotlin_name: String,
    /// Go directory of the table unit: the path of table.go_package, default NAME.
    pub go_package: String,
    /// Go package name of the table unit: the name after the semicolon of table.go_package, else the last element of its path.
    pub go_pkg: String,
    /// Directory of the Rust table unit: the path of table.rust_dir, empty for the output root.
    pub rust_dir: String,
    /// The proto files of the services of the run, sorted and each once: the Source of the generated header.
    pub sources: Vec<String>,
    /// The number of table entries, removed ones included (n).
    pub count: u32,
    /// d(0)..d(n).
    pub digests: Vec<Digest>,
    /// The schema digest.
    pub schema: Digest,
    /// The highest channel of the run plus one.
    pub channels_needed: u64,
    /// 1 when any live item of the run streams, else 0.
    pub stream_window_needed: u32,
    /// The largest payload of the table, in bytes, at least 1: a link needs 1..65535.
    pub max_message: u64,
    /// The ids of the removed entries.
    pub retired: Vec<u32>,
    /// The handler table entries of the whole link for the role of the run: the sum of the services' own and the retired ids.
    pub handlers_needed: u32,
}

/// The upper camel case of a snake_case name: acme_link is AcmeLink.
pub fn upper_camel(snake: &str) -> String {
    snake.split('_').filter(|p| !p.is_empty()).map(|p| p[..1].to_uppercase() + &p[1..]).collect()
}

/// Builds the table of a run from its services (with their items), its lock entries and its digests.
pub fn build(
    svcs: &[Service],
    entries: &[Entry],
    digests: &[Digest],
    schema: Digest,
    channels_needed: u64,
    cfg: &Config,
    opts: &Opts,
) -> Table {
    let rule = &cfg.table;
    let name = rule.name.clone().unwrap_or_else(|| "link".into());
    let go_spec = rule.go_package.clone().unwrap_or(name.clone());
    let items = || svcs.iter().flat_map(|s| &s.items);
    let retired: Vec<u32> = entries.iter().filter(|e| e.removed).map(|e| e.id).collect();
    let own: u32 = svcs.iter().map(|s| members(s, opts.role).handlers_needed).sum();
    let mut sources: Vec<String> = svcs.iter().map(|s| s.file.clone()).collect();
    sources.sort();
    sources.dedup();
    Table {
        c_prefix: rule.c_prefix.clone().unwrap_or(format!("{name}_table")),
        cpp_namespace: rule.cpp_namespace.clone().unwrap_or(format!("{name}_table")),
        kotlin_package: rule.kotlin_package.clone().unwrap_or(name.clone()),
        kotlin_name: rule.kotlin_name.clone().unwrap_or(format!("{}Table", upper_camel(&name))),
        go_package: crate::names_go::split(&go_spec).0.to_string(),
        go_pkg: crate::names_go::package_name(&go_spec),
        rust_dir: rule.rust_dir.clone().unwrap_or_default(),
        name,
        sources,
        count: entries.len() as u32,
        digests: digests.to_vec(),
        schema,
        channels_needed,
        stream_window_needed: u32::from(items().any(|i| i.streams())),
        max_message: items().flat_map(|i| [i.input.max_size, i.output.max_size]).max().unwrap_or(0).max(1),
        handlers_needed: own + retired.len() as u32,
        retired,
    }
}

impl Model {
    /// The output path of the Rust table unit: the directory of table.rust_dir, then NAME_table.rs.
    pub fn table_rust_path(&self) -> String {
        super::rust::join(&self.table.rust_dir, &format!("{}_table.rs", self.table.name))
    }
    /// The output path of the Go table unit: the directory of table.go_package, then NAME.table.go.
    pub fn table_go_path(&self) -> String {
        format!("{}/{}.table.go", self.table.go_package, self.table.name)
    }
    /// The output path of the Kotlin table unit: the package as directories, then the name and .kt.
    pub fn table_kotlin_path(&self) -> String {
        format!("{}/{}.kt", self.table.kotlin_package.replace('.', "/"), self.table.kotlin_name)
    }
}
