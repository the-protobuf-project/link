//! The C++ and Kotlin names of a service that sit in one scope: the constants of a namespace (NAME.link.hpp, NAME.service.hpp and the
//! table unit), and the members of the Kotlin object and classes. The members of the C++ service class are in cpp_names.rs.

use super::clash::Written as W;
use super::kotlin::member;
use super::{Model, Service};
use crate::emit::size_msgs;
use crate::names::{short, upper};
use crate::opts::Api;

/// The size constants of the payload messages: kXMaxSize, once for each message that is not google.protobuf.Empty.
fn sizes<'a>(s: &'a Service, ns: &str, out: &mut Vec<W<'a>>) {
    for m in size_msgs(s).iter().filter(|m| m.full_name != "google.protobuf.Empty") {
        let n = format!("k{}MaxSize", short(&m.full_name, &m.package));
        out.push(W::plugin(ns, n.clone(), "constant", format!("the size constant of {}", m.full_name)));
    }
}

/// The constants of NAME.link.hpp: the numbers of the table, then the descriptor and deadline of each item (the id of a stream).
pub fn cpp_flat(s: &Service) -> Vec<W<'_>> {
    let ns = &s.cpp_namespace;
    let mut v = vec![];
    for n in ["TableSize", "NamesDigest", "SchemaDigest", "PrefixDigests", "Retired", "ChannelsNeeded"] {
        v.push(W::plugin(ns, format!("k{n}"), "constant", format!("the constant k{n} of the flat header")));
    }
    sizes(s, ns, &mut v);
    for i in &s.items {
        let n = &i.proto_name;
        if i.streams() {
            v.push(W::method(ns, i, format!("k{n}Id"), "constant", "the id constant"));
            continue;
        }
        v.push(W::method(ns, i, format!("k{n}"), "constant", "the descriptor"));
        if i.kind != "topic" {
            v.push(W::method(ns, i, format!("k{n}Deadline"), "constant", "the deadline constant"));
        }
    }
    v
}

/// The names of NAME.service.hpp in the namespace: the codecs witness, the service class, the sizes, the descriptors and deadlines.
pub fn cpp_service(s: &Service) -> Vec<W<'_>> {
    let (ns, n) = (&s.cpp_namespace, &s.proto_name);
    let mut v = vec![
        W::plugin(ns, format!("{n}Codecs"), "type", "the codecs witness of the service"),
        W::plugin(ns, n.clone(), "type", "the service class"),
    ];
    sizes(s, ns, &mut v);
    for i in &s.items {
        v.push(W::method(ns, i, format!("k{}", i.proto_name), "constant", "the descriptor"));
        if i.kind != "topic" {
            v.push(W::method(ns, i, format!("k{}Deadline", i.proto_name), "constant", "the deadline constant"));
        }
    }
    v
}

/// The names of NAME.table.hpp, and with them the service names of the services in the namespace of the table unit.
pub fn cpp_table(m: &Model) -> Vec<W<'_>> {
    let ns = &m.table.cpp_namespace;
    let mut v = vec![W::plugin(ns, "Fits", "function", "the Fits function of the table unit")];
    for n in [
        "TableSize",
        "NamesDigest",
        "SchemaDigest",
        "PrefixDigests",
        "Names",
        "Retired",
        "ChannelsNeeded",
        "MaxMessage",
        "StreamWindowNeeded",
        "HandlersNeeded",
    ] {
        v.push(W::plugin(ns, format!("k{n}"), "constant", format!("the constant k{n} of the table unit")));
    }
    for s in m.services.iter().filter(|s| &s.cpp_namespace == ns) {
        v.extend(cpp_service(s));
    }
    v
}

/// The members of the Kotlin codecs and service classes: the name of each method in lower camel case.
pub fn kotlin_members(s: &Service, api: Api) -> Vec<W<'_>> {
    let all = api == Api::Service;
    s.items
        .iter()
        .filter(|i| all || !i.streams())
        .map(|i| W::method("members", i, member(i), "member", &format!("the member of {}", i.proto_name)))
        .collect()
}

/// The constants of the Kotlin object of a service: the two sizes and the window, then those of each method.
pub fn kotlin_constants(s: &Service) -> Vec<W<'_>> {
    let mut v = vec![];
    for n in ["HOST_TO_DEVICE_MAX_SIZE", "DEVICE_TO_HOST_MAX_SIZE", "STREAM_WINDOW_NEEDED"] {
        v.push(W::plugin("object", n, "constant", format!("the constant {n} of the object")));
    }
    for i in &s.items {
        let u = upper(&i.name);
        v.push(W::method("object", i, format!("{u}_ID"), "constant", "the id constant"));
        v.push(W::method("object", i, format!("{u}_CHANNEL"), "constant", "the channel constant"));
        if i.kind != "topic" {
            v.push(W::method("object", i, format!("{u}_DEADLINE_MS"), "constant", "the deadline constant"));
        } else if i.delivery == "acknowledged" {
            v.push(W::method("object", i, format!("{u}_ACKNOWLEDGED"), "constant", "the acknowledged flag"));
        }
    }
    v
}
