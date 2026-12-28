//! The keys of link.yaml that belong to the rust target: the directory and name of a service, of the table unit, rust_crate and rust_paths.

use super::read::text;
use crate::names::is_ident;
use crate::names_rust::{is_module_path, is_type_name};
use crate::yaml::{Node, V};

/// A rust_dir of the generated code: a relative directory of identifiers below the output root, or empty for the root itself.
pub fn dir(n: &Node, key: &str, label: &str) -> Result<Option<String>, String> {
    let Some(s) = text(n, key, &[])? else { return Ok(None) };
    let line = n.get(key).map_or(n.line, |v| v.line);
    if s.is_empty() || s.split('/').all(|p| is_ident(p) && !p.starts_with(|c: char| c.is_ascii_digit())) {
        return Ok(Some(s));
    }
    Err(format!(
        "link.yaml line {line}: {label} must be a relative directory (identifiers separated by /, no .., not starting with /), found \"{s}\""
    ))
}

/// services[].rust_name: an upper camel case Rust identifier.
pub fn name(n: &Node) -> Result<Option<String>, String> {
    let Some(v) = n.get("rust_name") else { return Ok(None) };
    let s = v.str().unwrap_or("");
    if is_type_name(s) {
        return Ok(Some(s.to_string()));
    }
    Err(format!(
        "link.yaml line {}: services[].rust_name must be an upper camel case Rust identifier (a capital, then letters and digits, not Self), found \"{s}\"",
        v.line
    ))
}

/// rust_crate: the module path in front of the modules of the payload types.
pub fn krate(n: &Node) -> Result<Option<String>, String> {
    let Some(v) = n.get("rust_crate") else { return Ok(None) };
    let s = v.str().unwrap_or("");
    if is_module_path(s) {
        return Ok(Some(s.to_string()));
    }
    Err(format!(
        "link.yaml line {}: rust_crate must be a Rust module path (identifiers separated by ::, optionally starting with :: or with crate, self or super), found \"{s}\"",
        v.line
    ))
}

/// Reads rust_paths: a map from a proto package to the Rust module path of its messages.
pub fn paths(n: Option<&Node>) -> Result<Vec<(String, String, usize)>, String> {
    let Some(n) = n else { return Ok(vec![]) };
    let V::Map(m) = &n.v else {
        return Err(format!("link.yaml line {}: rust_paths must be a map from a proto package to a Rust module path", n.line));
    };
    let mut out = vec![];
    for (pkg, v) in m {
        if !pkg.split('.').all(is_ident) {
            return Err(format!(
                "link.yaml line {}: rust_paths: the key {pkg} must be a proto package (identifiers separated by dots)",
                v.line
            ));
        }
        let s = v.str().unwrap_or("");
        if !is_module_path(s) {
            return Err(format!(
                "link.yaml line {}: rust_paths: the value for {pkg} must be a Rust module path (identifiers separated by ::, optionally starting with :: or with crate, self or super), found \"{s}\"",
                v.line
            ));
        }
        out.push((pkg.clone(), s.to_string(), v.line));
    }
    Ok(out)
}
