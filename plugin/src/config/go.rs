//! The keys of link.yaml that belong to the go target: the package and name of a service, of the table unit, and go_packages.

use super::read::text;
use crate::names::is_ident;
use crate::names_go::{is_exported, is_go_keyword, split};
use crate::yaml::{Node, V};

/// A go_package of the generated code: a relative directory of identifiers (it is the directory of the output), and after a
/// semicolon the package name. Errors name the line.
pub fn dir(n: &Node, key: &str, label: &str) -> Result<Option<String>, String> {
    let Some(s) = text(n, key, &[])? else { return Ok(None) };
    let line = n.get(key).map_or(n.line, |v| v.line);
    let (dir, name) = split(&s);
    let dir_ok = !dir.is_empty()
        && dir.split('/').all(|p| {
            p.starts_with(|c: char| c.is_ascii_alphanumeric())
                && p.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-' || c == '.')
        });
    let name_ok = name.is_none_or(|x| is_ident(x) && !is_go_keyword(x));
    if dir_ok && name_ok {
        return Ok(Some(s));
    }
    Err(format!(
        "link.yaml line {line}: {label} must be a relative directory (elements of letters, digits, _, - and .), then \";name\" for the package name, found \"{s}\""
    ))
}

/// services[].go_name: an exported Go identifier.
pub fn name(n: &Node) -> Result<Option<String>, String> {
    let Some(v) = n.get("go_name") else { return Ok(None) };
    let s = v.str().unwrap_or("");
    if is_exported(s) {
        return Ok(Some(s.to_string()));
    }
    Err(format!(
        "link.yaml line {}: services[].go_name must be an exported Go identifier (a capital, then letters, digits and _), found \"{s}\"",
        v.line
    ))
}

/// Reads go_packages: a map from a proto file to the Go import path of its payload types (and after a semicolon the package name).
pub fn packages(n: Option<&Node>) -> Result<Vec<(String, String, usize)>, String> {
    let Some(n) = n else { return Ok(vec![]) };
    let V::Map(m) = &n.v else {
        return Err(format!("link.yaml line {}: go_packages must be a map from proto file to Go import path", n.line));
    };
    let mut out = vec![];
    for (file, v) in m {
        let s = v.str().unwrap_or("");
        let (path, name) = split(s);
        if path.is_empty() || path.contains(char::is_whitespace) || name.is_some_and(|x| !is_ident(x)) {
            return Err(format!(
                "link.yaml line {}: go_packages: the value for {file} must be a Go import path, then \";name\" for the package name, found \"{s}\"",
                v.line
            ));
        }
        out.push((file.clone(), s.to_string(), v.line));
    }
    Ok(out)
}
