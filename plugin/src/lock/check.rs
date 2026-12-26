//! Check mode (generator.md 9.2): the new lock must equal the committed text.

use super::{Entry, render};

/// Returns the "stale" error when the lock the generator computes differs from the committed text.
pub fn stale(committed: Option<&str>, old: &[Entry], new: &[Entry]) -> Option<String> {
    let Some(text) = committed else {
        return Some("link.lock is missing; run the generator in update mode and commit link.lock".into());
    };
    if text == render(new) {
        return None;
    }
    let what = new.iter().enumerate().find_map(|(i, e)| match old.get(i) {
        None => Some(format!("entry {} {} would be added", e.id, e.name)),
        Some(o) if o.removed != e.removed => Some(format!("entry {} would be marked removed", e.id)),
        Some(o) if o.name != e.name => Some(format!("entry {} would be renamed to {}", e.id, e.name)),
        _ => None,
    });
    let what = what.unwrap_or_else(|| "its text differs from the generated lock".into());
    Some(format!("link.lock is stale: {what}; run the generator in update mode and commit link.lock"))
}
