//! The small readers that every part of link.yaml uses: strict keys, integers, text from a list of words.

use crate::yaml::{Node, V};

/// Fails unless n is a map whose keys are all in allowed; the error names the line and the context.
pub fn keys(n: &Node, allowed: &[&str], ctx: &str) -> Result<(), String> {
    let V::Map(m) = &n.v else { return Err(format!("link.yaml line {}: {ctx} must be a map", n.line)) };
    for (k, v) in m {
        if !allowed.contains(&k.as_str()) {
            return Err(format!("link.yaml line {}: unknown key \"{k}\" in {ctx}", v.line));
        }
    }
    Ok(())
}

/// The integer under key, or None when the key is absent.
pub fn int(n: &Node, key: &str) -> Result<Option<u64>, String> {
    n.get(key)
        .map(|v| v.str().and_then(|s| s.parse().ok()).ok_or(format!("link.yaml line {}: {key} must be an integer", v.line)))
        .transpose()
}

/// The text under key, or None when the key is absent; allowed, when not empty, lists the only words that are accepted.
pub fn text(n: &Node, key: &str, allowed: &[&str]) -> Result<Option<String>, String> {
    let Some(v) = n.get(key) else { return Ok(None) };
    let s = v.str().unwrap_or("");
    if !allowed.is_empty() && !allowed.contains(&s) {
        return Err(format!("link.yaml line {}: {key} must be one of {}, found \"{s}\"", v.line, allowed.join(", ")));
    }
    Ok(Some(s.to_string()))
}
