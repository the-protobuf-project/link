//! link.lock (generator.md section 4): read, verify, write.

pub mod assign;
pub mod check;

use crate::digest::{Digest, creation_text, entry_hash, from_hex, hex, prefix};
use crate::yaml::{Node, V, parse as yaml};

/// The id of the first table position.
pub const FIRST_ID: u32 = 32;

/// One entry of the table, live or removed.
#[derive(Clone, Debug, PartialEq)]
pub struct Entry {
    /// Message id: position + 31.
    pub id: u32,
    /// topic or call.
    pub kind: String,
    /// Method full name.
    pub name: String,
    /// Input message full name.
    pub input: String,
    /// Output message full name.
    pub output: String,
    /// Entry hash.
    pub hash: Digest,
    /// Prefix digest d(k) up to this entry.
    pub digest: Digest,
    /// True for a tombstone.
    pub removed: bool,
    /// Creation text of an entry that was renamed.
    pub created_as: Option<String>,
}

impl Entry {
    /// The text the hash was made from: created_as when present, else the current fields.
    pub fn text(&self) -> String {
        self.created_as.clone().unwrap_or_else(|| creation_text(self.id, &self.kind, &self.name, &self.input, &self.output))
    }
}

fn entry(n: &Node) -> Result<Entry, String> {
    let V::Map(m) = &n.v else { return Err(format!("link.lock line {}: an entry must be a map", n.line)) };
    for (k, v) in m {
        if !["id", "kind", "name", "input", "output", "hash", "digest", "removed", "created_as"].contains(&k.as_str()) {
            return Err(format!("link.lock line {}: unknown key \"{k}\"", v.line));
        }
    }
    let s = |k: &str| n.get(k).and_then(Node::str).map(str::to_string).ok_or(format!("link.lock line {}: entry has no {k}", n.line));
    let d = |k: &str| from_hex(&s(k)?).ok_or(format!("link.lock line {}: {k} must be 8 lowercase hex digits", n.line));
    Ok(Entry {
        id: s("id")?.parse().map_err(|_| format!("link.lock line {}: id is not a number", n.line))?,
        kind: s("kind")?,
        name: s("name")?,
        input: s("input")?,
        output: s("output")?,
        hash: d("hash")?,
        digest: d("digest")?,
        removed: n.get("removed").and_then(Node::str) == Some("true"),
        created_as: s("created_as").ok(),
    })
}

/// The prefix digests d(0)..d(n) of entries whose hashes are given.
pub fn chain(hashes: impl Iterator<Item = Digest>) -> Vec<Digest> {
    let mut v = vec![[0u8; 4]];
    for h in hashes {
        v.push(prefix(v[v.len() - 1], h));
    }
    v
}

/// Reads and verifies a lock: strict keys, consecutive ids, hashes and digests recomputed, no live name twice.
pub fn parse(text: &str) -> Result<Vec<Entry>, String> {
    let root = yaml(text).map_err(|e| format!("link.lock {e}"))?;
    if root.get("version").and_then(Node::str) != Some("1") {
        return Err("link.lock: version must be 1".into());
    }
    let list = match root.get("entries").map(|n| &n.v) {
        Some(V::List(l)) => l.as_slice(),
        _ => &[],
    };
    let entries = list.iter().map(entry).collect::<Result<Vec<_>, _>>()?;
    let mut d = [0u8; 4];
    for (i, e) in entries.iter().enumerate() {
        let want = FIRST_ID + i as u32;
        if e.id != want {
            return Err(format!("link.lock entry {}: id must be {want} (position {})", e.id, i + 1));
        }
        let h = entry_hash(&e.text());
        if h != e.hash {
            return Err(format!(
                "link.lock entry {}: hash {} does not match the recomputed {}; the file was edited",
                e.id,
                hex(e.hash),
                hex(h)
            ));
        }
        d = prefix(d, e.hash);
        if d != e.digest {
            return Err(format!(
                "link.lock entry {}: digest {} does not match the recomputed {}; the file was edited",
                e.id,
                hex(e.digest),
                hex(d)
            ));
        }
        if !e.removed && entries[..i].iter().any(|o| !o.removed && o.name == e.name) {
            return Err(format!("link.lock entry {}: name {} is live twice", e.id, e.name));
        }
    }
    Ok(entries)
}

/// Writes the lock text.
pub fn render(entries: &[Entry]) -> String {
    let mut s = String::from("# link.lock: generated, commit it, do not edit, do not merge textually.\nversion: 1\n");
    if entries.is_empty() {
        return s + "entries: []\n";
    }
    s += "entries:\n";
    for e in entries {
        s += &format!(
            "  - id: {}\n    kind: {}\n    name: {}\n    input: {}\n    output: {}\n    hash: {}\n    digest: {}\n",
            e.id,
            e.kind,
            e.name,
            e.input,
            e.output,
            hex(e.hash),
            hex(e.digest)
        );
        if let Some(c) = &e.created_as {
            s += &format!("    created_as: {c}\n");
        }
        if e.removed {
            s += "    removed: true\n";
        }
    }
    s
}
