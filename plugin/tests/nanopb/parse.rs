//! What the nanopb test reads from files: the protos of a case, the contract of the plugin, the headers of nanopb.

use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

pub fn protos(dir: &Path) -> Vec<String> {
    fn walk(d: &Path, base: &Path, o: &mut Vec<String>) {
        for e in fs::read_dir(d).unwrap().flatten() {
            let p = e.path();
            if p.is_dir() { walk(&p, base, o) } else { o.push(p.strip_prefix(base).unwrap().display().to_string()) }
        }
    }
    let mut o = vec![];
    walk(dir, dir, &mut o);
    o.sort();
    o
}

/// The value after `"key": ` of every `"full_name": X, "max_size": N` pair of the contract: message -> the plugin's bound.
pub fn bounds(json: &str) -> BTreeMap<String, u64> {
    let mut m = BTreeMap::new();
    for part in json.split("\"full_name\": \"").skip(1) {
        let (name, rest) = part.split_once('"').unwrap();
        if let Some((_, n)) = rest.split_once("\"max_size\": ").filter(|(a, _)| !a.contains('}')) {
            let n: String = n.chars().take_while(char::is_ascii_digit).collect();
            m.entry(name.to_string()).or_insert(n.parse().unwrap());
        }
    }
    m
}

/// The `#define X_size N` lines of a header: C name -> nanopb's TYPE_size.
pub fn sizes(h: &str) -> BTreeMap<String, u64> {
    let words = h.lines().filter_map(|l| l.strip_prefix("#define ")).map(|l| l.split_whitespace().collect::<Vec<_>>());
    words
        .filter(|w| w.len() == 2 && w[0].ends_with("_size"))
        .filter_map(|w| Some((w[0].trim_end_matches("_size").into(), w[1].parse().ok()?)))
        .collect()
}

/// The structs of a header: C name -> the text of its body.
pub fn structs(h: &str) -> BTreeMap<String, String> {
    let mut m = BTreeMap::new();
    for part in h.split("typedef struct _").skip(1) {
        if let Some((name, rest)) = part.split_once(" {") {
            m.insert(name.to_string(), rest.split_once("\n} ").map_or(rest, |x| x.0).to_string());
        }
    }
    m
}

/// The text of the one NAME.link.json under dir.
pub fn walk_json(dir: &Path) -> String {
    for e in fs::read_dir(dir).unwrap().flatten() {
        let p = e.path();
        if p.is_dir() {
            let s = walk_json(&p);
            if !s.is_empty() {
                return s;
            }
        } else if p.to_string_lossy().ends_with(".link.json") {
            return fs::read_to_string(p).unwrap();
        }
    }
    String::new()
}
