//! Assignment of ids to methods (generator.md 4.2): stability, removal, rename, kind change.

use super::{Entry, FIRST_ID, chain};
use crate::digest::{creation_text, entry_hash};

/// The most entries a table may have.
pub const LIMIT: usize = 12256;

/// A live method as the model sees it.
#[derive(Clone, Debug)]
pub struct Live {
    /// Method full name.
    pub name: String,
    /// topic or call.
    pub kind: String,
    /// Input message.
    pub input: String,
    /// Output message.
    pub output: String,
    /// The old name from a renamed_from rule, with the line of the rule.
    pub renamed_from: Option<(String, usize)>,
}

fn same(e: &Entry, l: &Live) -> bool {
    e.kind == l.kind && e.input == l.input && e.output == l.output
}

/// Computes the new entries and the warnings (stderr only) from the old entries and the live methods.
pub fn assign(old: &[Entry], live: &[Live]) -> Result<(Vec<Entry>, Vec<String>), String> {
    let (mut es, mut warn) = (old.to_vec(), vec![]);
    let mut claimed = vec![false; es.len()];
    let mut done = vec![false; live.len()];
    for (li, l) in live.iter().enumerate() {
        if let Some(i) = es.iter().position(|e| !e.removed && e.name == l.name) {
            if same(&es[i], l) {
                (claimed[i], done[li]) = (true, true);
            } else {
                warn.push(format!("{}: kind or message type changed; entry {} is removed and a new id is assigned", l.name, es[i].id));
            }
        }
    }
    for (li, l) in live.iter().enumerate() {
        if done[li] {
            continue;
        }
        let Some((old_name, line)) = &l.renamed_from else { continue };
        match (0..es.len()).find(|&i| !es[i].removed && !claimed[i] && es[i].name == *old_name) {
            Some(i) if same(&es[i], l) => {
                if es[i].created_as.is_none() {
                    es[i].created_as = Some(creation_text(es[i].id, &es[i].kind, old_name, &es[i].input, &es[i].output));
                }
                es[i].name = l.name.clone();
                (claimed[i], done[li]) = (true, true);
            }
            Some(_) => warn.push(format!("{}: renamed_from {old_name} has another kind or type; a new id is assigned", l.name)),
            None => return Err(format!("link.yaml line {line}: renamed_from \"{old_name}\": no live lock entry has this name")),
        }
    }
    for (e, c) in es.iter_mut().zip(&claimed) {
        e.removed |= !c;
    }
    let mut fresh: Vec<&Live> = live.iter().zip(&done).filter(|(_, d)| !**d).map(|(l, _)| l).collect();
    fresh.sort_by(|a, b| a.name.as_bytes().cmp(b.name.as_bytes()));
    for l in fresh {
        let id = FIRST_ID + es.len() as u32;
        let h = entry_hash(&creation_text(id, &l.kind, &l.name, &l.input, &l.output));
        es.push(Entry {
            id,
            kind: l.kind.clone(),
            name: l.name.clone(),
            input: l.input.clone(),
            output: l.output.clone(),
            hash: h,
            digest: [0; 4],
            removed: false,
            created_as: None,
        });
    }
    if es.len() > LIMIT {
        return Err(format!("link.lock would have {} entries; the limit is {LIMIT}", es.len()));
    }
    if es.len() >= 12000 {
        warn.push(format!("link.lock has {} entries; the limit is {LIMIT}", es.len()));
    }
    let d = chain(es.iter().map(|e| e.hash));
    es.iter_mut().zip(d.iter().skip(1)).for_each(|(e, d)| e.digest = *d);
    Ok((es, warn))
}
