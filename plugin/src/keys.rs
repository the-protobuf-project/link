//! A link.yaml key whose value is a name: an identifier, or a package of identifiers separated by dots.

use crate::names::is_ident;
use crate::yaml::Node;

/// The value of key in the map n, or None when the key is absent; an error names the line when it is not a name.
pub fn ident(n: &Node, key: &str, dotted: bool) -> Result<Option<String>, String> {
    ident_as(n, key, dotted, key)
}

/// Like [`ident`], with the key shown in the error as label (table.kotlin_name).
pub fn ident_as(n: &Node, key: &str, dotted: bool, label: &str) -> Result<Option<String>, String> {
    let Some(v) = n.get(key) else { return Ok(None) };
    let s = v.str().unwrap_or("");
    let valid = if dotted { s.split('.').all(is_ident) } else { is_ident(s) };
    let what = if dotted { "a package name (identifiers separated by dots)" } else { "an identifier" };
    if valid { Ok(Some(s.to_string())) } else { Err(format!("link.yaml line {}: {label} must be {what}, found \"{s}\"", v.line)) }
}
