//! The keys of link.yaml that belong to services and to the run: services[], table and removed_services (generator.md 2.4).

use super::read::{keys, text};
use super::{go, rust, swift};
use crate::keys::{ident, ident_as};
use crate::names::is_ident;
use crate::yaml::{Node, V};

/// A rule for a service.
#[derive(Clone, Debug, Default)]
pub struct ServiceRule {
    /// Glob on the service full name.
    pub pat: String,
    /// C symbol prefix.
    pub c_prefix: Option<String>,
    /// C++ namespace a::b.
    pub cpp_namespace: Option<String>,
    /// Kotlin package a.b.c of the generated file.
    pub kotlin_package: Option<String>,
    /// Kotlin name of the object and the file: NAME is NAME.kt and the object NAME.
    pub kotlin_name: Option<String>,
    /// The path without extension of the files NAME.link.h, NAME.link.c and NAME.link.hpp of this service.
    pub file_stem: Option<String>,
    /// Go package of the generated file: the directory a/b/link, and after a semicolon the package name.
    pub go_package: Option<String>,
    /// Go name of the service object and of the file NAME.link.go (its snake case).
    pub go_name: Option<String>,
    /// The stem of the Swift names of the service: the default is the service name as written.
    pub swift_name: Option<String>,
    /// Directory of the Rust file of this service below the output root.
    pub rust_dir: Option<String>,
    /// Rust name of the service type and, in snake case, of the file NAME_link.rs.
    pub rust_name: Option<String>,
}

/// The table: key of link.yaml; each None is the default of 2.4, which the model fills in.
#[derive(Clone, Debug, Default)]
pub struct TableRule {
    /// table.name: snake_case, the name of the table unit.
    pub name: Option<String>,
    /// table.c_prefix.
    pub c_prefix: Option<String>,
    /// table.cpp_namespace a::b.
    pub cpp_namespace: Option<String>,
    /// table.kotlin_package a.b.c.
    pub kotlin_package: Option<String>,
    /// table.kotlin_name.
    pub kotlin_name: Option<String>,
    /// table.go_package: the directory of the Go table unit, and after a semicolon the package name.
    pub go_package: Option<String>,
    /// table.rust_dir: the directory of the Rust table unit; empty is the output root.
    pub rust_dir: Option<String>,
}

/// One entry of removed_services: a service full name and its line in link.yaml.
#[derive(Clone, Debug, PartialEq)]
pub struct Removed {
    /// Line in link.yaml.
    pub line: usize,
    /// The service full name.
    pub name: String,
}

const SERVICE_KEYS: [&str; 11] = [
    "match",
    "c_prefix",
    "cpp_namespace",
    "kotlin_package",
    "kotlin_name",
    "file_stem",
    "go_package",
    "go_name",
    "rust_dir",
    "rust_name",
    "swift_name",
];
const OUTPUT_ENDINGS: [&str; 7] = [".proto", ".h", ".c", ".hpp", ".kt", ".json", ".link"];

fn file_stem(n: &Node) -> Result<Option<String>, String> {
    let Some(s) = text(n, "file_stem", &[])? else { return Ok(None) };
    let line = n.get("file_stem").map_or(n.line, |v| v.line);
    let bad = s.is_empty()
        || s.starts_with('/')
        || s.ends_with('/')
        || s.contains('\\')
        || s.split('/').any(|p| p.is_empty() || p == "." || p == "..")
        || OUTPUT_ENDINGS.iter().any(|e| s.ends_with(e));
    if bad {
        return Err(format!(
            "link.yaml line {line}: file_stem must be a relative path without an extension (no .., no .proto, .h, .c, .hpp, .kt, .json or .link at its end), found \"{s}\""
        ));
    }
    Ok(Some(s))
}

/// Reads services[]; every error names the line.
pub fn services(list: &[Node]) -> Result<Vec<ServiceRule>, String> {
    let mut out = vec![];
    for (i, s) in list.iter().enumerate() {
        keys(s, &SERVICE_KEYS, &format!("services[{i}]"))?;
        out.push(ServiceRule {
            pat: text(s, "match", &[])?.unwrap_or_default(),
            c_prefix: text(s, "c_prefix", &[])?,
            cpp_namespace: text(s, "cpp_namespace", &[])?,
            kotlin_package: ident(s, "kotlin_package", true)?,
            kotlin_name: ident(s, "kotlin_name", false)?,
            file_stem: file_stem(s)?,
            go_package: go::dir(s, "go_package", "services[].go_package")?,
            go_name: go::name(s)?,
            swift_name: swift::name(s)?,
            rust_dir: rust::dir(s, "rust_dir", "services[].rust_dir")?,
            rust_name: rust::name(s)?,
        });
    }
    Ok(out)
}

fn namespace(n: &Node, key: &str) -> Result<Option<String>, String> {
    let Some(s) = text(n, key, &[])? else { return Ok(None) };
    if s.split("::").all(is_ident) {
        return Ok(Some(s));
    }
    Err(format!(
        "link.yaml line {}: table.{key} must be a C++ namespace (identifiers separated by ::), found \"{s}\"",
        n.get(key).map_or(0, |v| v.line)
    ))
}

fn snake_name(n: &Node) -> Result<Option<String>, String> {
    let Some(s) = text(n, "name", &[])? else { return Ok(None) };
    let ok = s.starts_with(|c: char| c.is_ascii_lowercase()) && s.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_');
    if ok {
        return Ok(Some(s));
    }
    let line = n.get("name").map_or(0, |v| v.line);
    Err(format!(
        "link.yaml line {line}: table.name must be a snake_case identifier (lower case letters, digits and _, starting with a letter), found \"{s}\""
    ))
}

/// Reads the table key; None is the key absent.
pub fn table(n: Option<&Node>) -> Result<TableRule, String> {
    let Some(n) = n else { return Ok(TableRule::default()) };
    keys(n, &["name", "c_prefix", "cpp_namespace", "kotlin_package", "kotlin_name", "go_package", "rust_dir"], "table")?;
    Ok(TableRule {
        name: snake_name(n)?,
        c_prefix: ident_as(n, "c_prefix", false, "table.c_prefix")?,
        cpp_namespace: namespace(n, "cpp_namespace")?,
        kotlin_package: ident_as(n, "kotlin_package", true, "table.kotlin_package")?,
        kotlin_name: ident_as(n, "kotlin_name", false, "table.kotlin_name")?,
        go_package: go::dir(n, "go_package", "table.go_package")?,
        rust_dir: rust::dir(n, "rust_dir", "table.rust_dir")?,
    })
}

/// Reads removed_services: a list of service full names, each once.
pub fn removed(n: Option<&Node>) -> Result<Vec<Removed>, String> {
    let Some(n) = n else { return Ok(vec![]) };
    let V::List(l) = &n.v else { return Err(format!("link.yaml line {}: removed_services must be a list of service full names", n.line)) };
    let mut out: Vec<Removed> = vec![];
    for e in l {
        let name = e.str().unwrap_or("");
        if name.is_empty() || !name.split('.').all(is_ident) {
            let found = if e.str().is_some() { format!("\"{name}\"") } else { "a list or a map".into() };
            return Err(format!(
                "link.yaml line {}: removed_services must hold service full names (identifiers separated by dots), found {found}",
                e.line
            ));
        }
        if out.iter().any(|r| r.name == name) {
            return Err(format!("link.yaml line {}: removed_services names {name} twice", e.line));
        }
        out.push(Removed { line: e.line, name: name.to_string() });
    }
    Ok(out)
}
