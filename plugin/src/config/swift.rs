//! The keys of link.yaml that belong to the swift target: services[].swift_name.

use crate::names::is_swift_keyword;
use crate::yaml::Node;

/// services[].swift_name: the stem of the Swift names of a service, an upper camel case identifier (Pump gives PumpLink,
/// PumpLinkCodecs, PumpService, one port type PumpPing for each method, and the file PumpLink.swift).
pub fn name(n: &Node) -> Result<Option<String>, String> {
    let Some(v) = n.get("swift_name") else { return Ok(None) };
    let s = v.str().unwrap_or("");
    let upper = s.starts_with(|c: char| c.is_ascii_uppercase()) && s.chars().all(|c| c.is_ascii_alphanumeric());
    if upper && !is_swift_keyword(s) {
        return Ok(Some(s.to_string()));
    }
    Err(format!(
        "link.yaml line {}: services[].swift_name must be an upper camel case identifier (a capital, then letters and digits, not a Swift keyword such as Self, Type, Protocol or Any), found \"{s}\"",
        v.line
    ))
}
