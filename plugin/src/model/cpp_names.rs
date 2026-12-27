//! The names of the C++ service class that a method cannot have (generator.md 12.4, 12.13.4 rule 5): the accessor of a member is named
//! exactly after its method, so a method called Use, Fits, Codecs, status, kMaxMessage, kStreamWindowNeeded, kHandlersNeeded, kHandled or bound_, or after the service itself, would meet a member of the class.

use super::{Item, Service};
use crate::opts::{Api, Opts};

/// What a method name meets in the service class, if anything: the words of the error text after "is also".
fn meets(service: &str, method: &str) -> Option<&'static str> {
    match method {
        "Use" => Some("the factory of the service class"),
        "Fits" => Some("the Fits function of the service class"),
        "Codecs" => Some("the Codecs type of the service class"),
        "status" => Some("the status function of the service class"),
        "kMaxMessage" | "kStreamWindowNeeded" | "kHandlersNeeded" => Some("a constant of the service class"),
        "kHandled" | "bound_" => Some("a private member of the service class"),
        m if m == service => Some("the name of the service class"),
        _ => None,
    }
}

/// The errors of the methods whose C++ accessor would be a member of the service class; items holds the live items of each service.
/// Only under api=service with the target cpp, the only place that writes the class.
pub fn clashes(svcs: &[Service], items: &[Vec<&Item>], opts: &Opts) -> Vec<String> {
    if opts.api != Api::Service || !opts.targets.iter().any(|t| t == "cpp") {
        return vec![];
    }
    let mut errs = vec![];
    for (s, its) in svcs.iter().zip(items) {
        for i in its {
            if let Some(what) = meets(&s.proto_name, &i.proto_name) {
                errs.push(format!("{}: its C++ accessor {} is also {what}; rename the method in the proto", i.full_name, i.proto_name));
            }
        }
    }
    errs
}
