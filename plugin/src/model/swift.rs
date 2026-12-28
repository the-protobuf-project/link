//! Swift names of a run (generator.md 12.17): the namespace and file of each service and of the table unit, the member names of
//! the generated types, and the checks only the swift target needs. Nothing here runs unless the target swift is on.

use super::clash::{Written as W, refuse};
use super::table::upper_camel;
use super::{Item, Model, Service};
use crate::config::Config;
use crate::emit::size_msgs;
use crate::model::kotlin::{MAX_MESSAGE_LIMIT, codec_param};
use crate::names::{is_swift_keyword, lower_camel};
use crate::opts::Opts;
use std::collections::BTreeMap;

/// The member of the generated types for an item: its name with the first letter in lower case (setInterval); a Swift keyword
/// (default) gets the kind after it (defaultMethod), so that no name needs backticks.
pub fn member(i: &Item) -> String {
    let n = lower_camel(&i.proto_name);
    if is_swift_keyword(&n) { format!("{n}{}", if i.kind == "topic" { "Topic" } else { "Method" }) } else { n }
}

/// The name of the table unit type and of its file: the upper camel case of table.name plus Table (LinkTable).
pub fn table_name(m: &Model) -> String {
    format!("{}Table", upper_camel(&m.table.name))
}

/// The output path of the table unit: the type name and .swift, at the output root.
pub fn table_path(m: &Model) -> String {
    format!("{}.swift", table_name(m))
}

/// The namespace type of a service: the stem and Link (PumpLink).
pub fn link_name(s: &Service) -> String {
    format!("{}Link", s.swift_name)
}

/// The codecs type of a service (PumpLinkCodecs).
pub fn codecs_name(s: &Service) -> String {
    format!("{}Codecs", link_name(s))
}

/// The service type (PumpService).
pub fn service_name(s: &Service) -> String {
    format!("{}Service", s.swift_name)
}

/// The port type of an item: the stem and the method name as written (PumpPing).
pub fn port_name(s: &Service, i: &Item) -> String {
    format!("{}{}", s.swift_name, i.proto_name)
}

/// The output path of a service: the namespace type and .swift, at the output root.
pub fn path(s: &Service) -> String {
    format!("{}.swift", link_name(s))
}

/// The names that a service writes inside its types, for role both: the scopes are the types, so the same name in two is fine.
fn inside<'a>(s: &'a Service, codecs: &[String]) -> Vec<W<'a>> {
    let (ns, cs, sv) = (link_name(s), codecs_name(s), service_name(s));
    let mut v = vec![];
    for fixed in ["hostToDeviceMaxSize", "deviceToHostMaxSize", "streamWindowNeeded", "use"] {
        v.push(W::plugin(&ns, fixed, "constant", "a name of the service namespace"));
    }
    v.extend(codecs.iter().map(|c| W::plugin(&cs, c.clone(), "parameter", "the codec parameter of a payload type")));
    v.extend(["link", "codecs"].map(|n| W::plugin(&sv, n, "property", "a property of the service type")));
    for i in &s.items {
        let m = member(i);
        let last = if i.kind != "topic" { format!("{m}Deadline") } else { format!("{m}Acknowledged") };
        for n in [format!("{m}ID"), format!("{m}Channel"), last] {
            v.push(W::method(&ns, i, n, "constant", "a constant"));
        }
        v.push(W::method(&cs, i, m.clone(), "property", "the descriptor"));
        v.push(W::method(&sv, i, m, "property", "the port"));
    }
    v
}

/// The type names of the whole run: one module holds them all.
fn types(m: &Model) -> Vec<W<'_>> {
    let mut v = vec![W::plugin("", table_name(m), "type", "the table unit")];
    let mut stems = std::collections::BTreeSet::new();
    // A stem two services share is told once, by the file check; the types that follow from it would only repeat the error.
    for s in m.services.iter().filter(|s| stems.insert(s.swift_name.clone())) {
        for (n, what) in [(link_name(s), "the namespace"), (codecs_name(s), "the codecs type"), (service_name(s), "the service type")] {
            v.push(W::plugin("", n, "type", format!("{what} of {}", s.full_name)));
        }
        v.extend(s.items.iter().map(|i| W::method("", i, port_name(s, i), "type", "the port type")));
    }
    v
}

/// Sets the Swift names of every service and checks them; every error names the service.
pub fn finish(m: &mut Model, cfg: &Config, opts: &Opts) -> Result<(), Vec<String>> {
    if !opts.targets.iter().any(|t| t == "swift") {
        return Ok(());
    }
    for s in &mut m.services {
        s.swift_name = cfg.service(&s.full_name).and_then(|r| r.swift_name.clone()).unwrap_or_else(|| s.proto_name.clone());
    }
    let fix = "rename the method in the proto, or set services[].swift_name in link.yaml";
    let mut errs = refuse("Swift", &types(m), false, fix);
    let mut files = BTreeMap::<String, String>::new();
    for s in &m.services {
        if let Some(o) = files.insert(path(s), s.full_name.clone()) {
            errs.push(format!(
                "{} and {o}: both write the file {}; set services[].swift_name for one of them in link.yaml",
                s.full_name,
                path(s)
            ));
        }
        let msgs = size_msgs(s);
        let short = |x: &crate::model::MessageRef| crate::names::short(&x.full_name, &x.package);
        for (n, a) in msgs.iter().enumerate() {
            if msgs[..n].iter().any(|b| short(b) == short(a)) {
                errs.push(format!("{}: swift: two payload types are both called {}", s.full_name, short(a)));
            }
        }
        let params: Vec<String> = msgs.iter().map(|c| codec_param(&c.full_name, &c.package)).collect();
        errs.extend(refuse("Swift", &inside(s, &params), false, fix));
        let biggest = s.items.iter().flat_map(|i| [i.input.max_size, i.output.max_size]).max().unwrap_or(0);
        if biggest > MAX_MESSAGE_LIMIT {
            errs.push(format!(
                "{}: swift: a payload can be {biggest} bytes, LinkConfig.maxMessage is at most {MAX_MESSAGE_LIMIT}",
                s.full_name
            ));
        }
    }
    if errs.is_empty() { Ok(()) } else { Err(errs) }
}
