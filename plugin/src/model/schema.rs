//! The canonical schema text of generator.md 5.4.

use crate::desc::Field;
use crate::request::Request;
use std::collections::{BTreeMap, BTreeSet};

fn flags(f: &Field) -> String {
    let v: Vec<&str> = [(f.delimited, "delimited"), (f.expanded, "expanded"), (f.required, "required")]
        .iter()
        .filter(|(on, _)| *on)
        .map(|(_, n)| *n)
        .collect();
    v.join(",")
}

/// The canonical text of the messages and enums reachable from the root messages.
pub fn text(req: &Request, roots: &[String]) -> Result<String, String> {
    let msgs: BTreeMap<&str, _> = req.messages.iter().map(|m| (m.full_name.as_str(), m)).collect();
    let enums: BTreeMap<&str, _> = req.enums.iter().map(|e| (e.full_name.as_str(), e)).collect();
    let (mut seen_m, mut seen_e) = (BTreeSet::new(), BTreeSet::new());
    let mut todo: Vec<&str> = roots.iter().map(String::as_str).collect();
    while let Some(n) = todo.pop() {
        let m = msgs.get(n).ok_or(format!("unknown message type {n}"))?;
        if !seen_m.insert(n) {
            continue;
        }
        for f in &m.fields {
            match f.ty.as_str() {
                "message" => todo.push(&f.type_name),
                "enum" if enums.contains_key(f.type_name.as_str()) => {
                    seen_e.insert(f.type_name.as_str());
                }
                "enum" => return Err(format!("unknown enum type {}", f.type_name)),
                _ => {}
            }
        }
    }
    let mut out = String::new();
    for n in &seen_m {
        out += &format!("M|{n}\n");
        let mut fs: Vec<&Field> = msgs[n].fields.iter().collect();
        fs.sort_by_key(|f| f.number);
        for f in fs {
            out += &format!("F|{}|{}|{}|{}|{}|{}\n", f.number, f.card, f.ty, f.type_name, f.map_key, flags(f));
        }
    }
    for n in &seen_e {
        let e = enums[n];
        out += &format!("E|{n}|{}\n", if e.closed { "closed" } else { "open" });
        for v in &e.values {
            out += &format!("V|{v}\n");
        }
    }
    Ok(out)
}
