//! The kiln facts of methods (generator.md 2.2): method class, resource, idempotent, read only and summary.
//!
//! They come from a file in the shape of `kiln --emit=facts` (parameter facts=PATH) or from the Context that kiln
//! attaches to the request (facts=context). Without either, the plugin guesses and lists the guessed fields in the contract.

use crate::json::{self, Json};
use crate::model::Item;
use crate::wire::fields;
use std::collections::BTreeMap;

/// The only facts format the plugin reads.
pub const FORMAT: &str = "kiln.facts.v1";
/// The field of the request that carries kiln's Context.
pub const CONTEXT_FIELD: u32 = 536_870_911;

/// The facts of one method; a member that is None was not in the input.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct MethodFacts {
    /// aip.method_class.
    pub class: Option<String>,
    /// aip.idempotent.
    pub idempotent: Option<bool>,
    /// aip.read_only.
    pub read_only: Option<bool>,
    /// aip.resource: Some(None) is a known "no resource", Some(Some(name)) the resource name.
    pub resource: Option<Option<String>>,
    /// aip.summary.
    pub summary: Option<String>,
}

/// The facts of every method of the input, by method full name.
#[derive(Clone, Debug, Default)]
pub struct Facts {
    /// False when the run had no facts at all.
    pub present: bool,
    /// Methods by full name.
    pub methods: BTreeMap<String, MethodFacts>,
}

fn value<'a>(facts: &'a Json, key: &str) -> Option<&'a Json> {
    facts.get(key)?.get("value")
}

/// Reads the JSON that `kiln --emit=facts` prints; another format or a malformed text is an error.
pub fn parse(text: &str) -> Result<Facts, String> {
    let doc = json::parse(text).map_err(|e| format!("facts: {e}"))?;
    match doc.get("version").and_then(Json::as_str) {
        Some(FORMAT) => {}
        other => return Err(format!("facts: format \"{}\" is not {FORMAT}", other.unwrap_or(""))),
    }
    let mut out = Facts { present: true, methods: BTreeMap::new() };
    for n in doc.get("nodes").map_or(&[][..], Json::items).iter().filter(|n| n.get("kind").and_then(Json::as_str) == Some("method")) {
        let (Some(name), Some(f)) = (n.get("name").and_then(Json::as_str), n.get("facts")) else { continue };
        let m = MethodFacts {
            class: value(f, "aip.method_class").and_then(Json::as_str).map(str::to_string),
            idempotent: value(f, "aip.idempotent").and_then(Json::as_bool),
            read_only: value(f, "aip.read_only").and_then(Json::as_bool),
            resource: value(f, "aip.resource").map(|r| r.get("name").and_then(Json::as_str).map(str::to_string)),
            summary: value(f, "aip.summary").and_then(Json::as_str).map(str::to_string),
        };
        out.methods.insert(name.to_string(), m);
    }
    Ok(out)
}

/// Reads the facts of a kiln Context (the bytes of field 536870911 of the request).
pub fn from_context(ctx: &[u8]) -> Result<Facts, String> {
    let (mut format, mut body) = (String::new(), None);
    for (n, v) in fields(ctx) {
        match n {
            4 => format = v.s(),
            5 => body = Some(v.s()),
            _ => {}
        }
    }
    if format != FORMAT {
        return Err(format!("the Context has facts format {format:?}, not {FORMAT}"));
    }
    parse(&body.ok_or("the Context has no facts")?)
}

impl Facts {
    /// Takes the fields of the item from the facts; each field without a fact stays the plugin's guess and is listed in derived.
    pub fn apply(&self, item: &mut Item) {
        let Some(f) = self.methods.get(&item.full_name) else { return };
        let mut derived = vec![];
        match &f.summary {
            Some(s) => item.doc = s.clone(),
            None => derived.push("doc"),
        }
        match f.idempotent {
            Some(b) => item.idempotent = b,
            None => derived.push("idempotent"),
        }
        match &f.class {
            Some(c) => item.method_class = c.clone(),
            None => derived.push("method_class"),
        }
        match f.read_only {
            Some(b) => item.read_only = b,
            None => derived.push("read_only"),
        }
        match &f.resource {
            Some(r) => item.resource = r.clone(),
            None => derived.push("resource"),
        }
        item.derived = derived;
    }
}
