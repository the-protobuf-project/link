//! The names that the emitters write for each service, checked after the model is built (generator.md 12.4, 12.13.4 item 5).

use super::clash::refuse;
use super::{Model, c_names, other_names};
use crate::opts::{Api, Opts};

/// What a method does when it meets a name of the plugin.
const RENAME: &str = "rename the method in the proto";

/// The errors of the names that two entries of one scope write, for every target that is on; empty when nothing meets.
pub fn clashes(m: &Model, opts: &Opts) -> Vec<String> {
    let on = |t: &str| opts.targets.iter().any(|x| x == t);
    let service = opts.api == Api::Service;
    let mut errs = vec![];
    for s in &m.services {
        if on("c") {
            errs.extend(refuse("C", &c_names::flat(s), true, RENAME));
            if service {
                errs.extend(refuse("C", &c_names::service(s), true, RENAME));
            }
        }
        if on("cpp") {
            errs.extend(refuse("C++", &other_names::cpp_flat(s), false, RENAME));
            if service {
                errs.extend(refuse("C++", &other_names::cpp_service(s), false, RENAME));
            }
        }
        if on("kotlin") {
            errs.extend(refuse("Kotlin", &other_names::kotlin_members(s, opts.api), false, RENAME));
            if service {
                errs.extend(refuse("Kotlin", &other_names::kotlin_constants(s), false, RENAME));
            }
        }
    }
    if on("cpp") && service {
        let fix = "rename the method in the proto, or set table.cpp_namespace (or services[].cpp_namespace) in link.yaml";
        errs.extend(refuse("C++", &other_names::cpp_table(m), false, fix));
    }
    // The flat header and the service header write some names alike; each error is told once.
    let mut seen = std::collections::HashSet::new();
    errs.retain(|e| seen.insert(e.clone()));
    errs
}
