//! The names that one emitter writes for one service, and the refusal of two that are one (generator.md 12.4, 12.13.4 item 5).
//! The lists are built for role=both, so that a proto that generates for one role generates for all of them. A name that two
//! methods write is refused, and so is a method that writes a name the plugin keeps for itself; nothing is renamed.

use super::Item;
use std::collections::BTreeSet;

/// Who writes a name.
#[derive(Clone, Copy)]
pub enum Owner<'a> {
    /// A method of the service: renaming it resolves the clash.
    Method(&'a Item),
    /// The plugin itself (the attach function, the id of a table) or a payload message.
    Plugin,
}

/// One name that an emitter writes.
pub struct Written<'a> {
    /// The struct or class that holds the name, or empty for the file; the same name in two scopes is two names.
    pub scope: String,
    /// The name as written.
    pub name: String,
    /// function, type, macro, variable, member or constant.
    pub kind: &'static str,
    /// What it is, for the error text: "the subscriber", "the attach function of the service".
    pub what: String,
    /// Who writes it.
    pub owner: Owner<'a>,
}

impl<'a> Written<'a> {
    /// A name of a method.
    pub fn method(scope: &str, i: &'a Item, name: String, kind: &'static str, what: &str) -> Self {
        Written { scope: scope.into(), name, kind, what: what.into(), owner: Owner::Method(i) }
    }
    /// A name that the plugin keeps: a fixed name, or one made from a payload message.
    pub fn plugin(scope: &str, name: impl Into<String>, kind: &'static str, what: impl Into<String>) -> Self {
        Written { scope: scope.into(), name: name.into(), kind, what: what.into(), owner: Owner::Plugin }
    }
}

/// The errors of a list of names, one for each name that a later entry writes after an earlier one; lang is C, C++ or Kotlin.
/// same_name tells that two methods of one snake_case name are the error of section 3 ("produced by"), which the C check keeps.
/// fix is the way out of a method that meets a name of the plugin.
pub fn refuse(lang: &str, names: &[Written], same_name: bool, fix: &str) -> Vec<String> {
    let mut errs = BTreeSet::new();
    let mut order = vec![];
    for (k, b) in names.iter().enumerate() {
        let Some(a) = names[..k].iter().find(|a| a.scope == b.scope && a.name == b.name) else { continue };
        let text = match (a.owner, b.owner) {
            (Owner::Method(x), Owner::Method(y)) if x.full_name == y.full_name || (same_name && x.name == y.name) => continue,
            (Owner::Method(x), Owner::Method(y)) => format!(
                "{} and {}: both write the {lang} {} {} ({} of the first, {} of the second); rename one of the methods in the proto",
                x.full_name, y.full_name, b.kind, b.name, a.what, b.what
            ),
            (Owner::Method(x), Owner::Plugin) => {
                format!("{}: its {lang} {} {} is also {}; {fix}", x.full_name, a.kind, a.name, b.what)
            }
            (Owner::Plugin, Owner::Method(y)) => {
                format!("{}: its {lang} {} {} is also {}; {fix}", y.full_name, b.kind, b.name, a.what)
            }
            (Owner::Plugin, Owner::Plugin) => continue,
        };
        if errs.insert(text.clone()) {
            order.push(text);
        }
    }
    order
}
