//! Helpers of the Rust service file (generator.md 12.16): the imports, the spelling of a payload type and a doc comment.

use super::{Ctx, size_msgs};
use crate::model::MessageRef;

/// Names that a payload import must not take: what the generated code itself writes or imports.
const TAKEN: &[&str] = &[
    "Arc",
    "BidiStream",
    "C",
    "ClientStream",
    "Codec",
    "Duration",
    "F",
    "Fut",
    "Future",
    "Link",
    "LinkError",
    "Method",
    "Receiver",
    "Result",
    "Sender",
    "ServerStream",
    "Status",
    "Stop",
    "Topic",
    "TypedSubscription",
    "Self",
];

/// The runtime and std names a file may import: (name, path). The import block keeps those that the code uses.
const KNOWN: &[(&str, &str)] = &[
    ("Arc", "std::sync::Arc"),
    ("Duration", "std::time::Duration"),
    ("Future", "std::future::Future"),
    ("Codec", "::link::codec::Codec"),
    ("Status", "::link::error::Status"),
    ("Link", "::link::program::Link"),
    ("LinkError", "::link::program::LinkError"),
    ("Method", "::link::program::Method"),
    ("Stop", "::link::program::Stop"),
    ("Topic", "::link::program::Topic"),
    ("BidiStream", "::link::program::typed::BidiStream"),
    ("ClientStream", "::link::program::typed::ClientStream"),
    ("Receiver", "::link::program::typed::Receiver"),
    ("Sender", "::link::program::typed::Sender"),
    ("ServerStream", "::link::program::typed::ServerStream"),
    ("TypedSubscription", "::link::program::typed::TypedSubscription"),
    ("call_server_stream", "::link::program::typed::call_server_stream"),
    ("call_typed", "::link::program::typed::call_typed"),
    ("open_bidi_stream", "::link::program::typed::open_bidi_stream"),
    ("open_client_stream", "::link::program::typed::open_client_stream"),
    ("publish_typed", "::link::program::typed::publish_typed"),
    ("serve_bidi_stream", "::link::program::typed::serve_bidi_stream"),
    ("serve_client_stream", "::link::program::typed::serve_client_stream"),
    ("serve_server_stream", "::link::program::typed::serve_server_stream"),
    ("serve_typed", "::link::program::typed::serve_typed"),
    ("subscribe_typed", "::link::program::typed::subscribe_typed"),
];

/// The payload types of a service file and the name each is imported under.
pub struct Imports {
    /// (path, name) in the order of first use; an `as` is written when the name is not the last element of the path.
    list: Vec<(String, String)>,
}

impl Imports {
    /// The payload types of the service of ctx, each once, with distinct names.
    pub fn of(ctx: &Ctx) -> Imports {
        let mut taken: Vec<String> = TAKEN.iter().map(|s| s.to_string()).chain(crate::model::rust::file_names(ctx.svc)).collect();
        let mut list: Vec<(String, String)> = vec![];
        for m in size_msgs(ctx.svc) {
            let t = &ctx.svc.rust.types[&m.full_name];
            if t.path.is_empty() || list.iter().any(|(p, _)| *p == t.path) {
                continue;
            }
            let (mut n, mut k) = (t.name.clone(), 1);
            while taken.contains(&n) {
                k += 1;
                n = format!("{}{k}", t.name);
            }
            taken.push(n.clone());
            list.push((t.path.clone(), n));
        }
        Imports { list }
    }

    /// The type of a payload message as the typed functions take it.
    pub fn ty(&self, ctx: &Ctx, m: &MessageRef) -> String {
        let t = &ctx.svc.rust.types[&m.full_name];
        if t.path.is_empty() {
            t.name.clone()
        } else {
            self.list.iter().find(|(p, _)| *p == t.path).map(|(_, n)| n.clone()).unwrap_or_default()
        }
    }

    /// The use lines for a body: std, then the runtime, then the payload types, each group sorted as rustfmt sorts it.
    pub fn block(&self, body: &str) -> String {
        let code: String = body.lines().filter(|l| !l.trim_start().starts_with("//")).collect::<Vec<_>>().join("\n");
        let words: Vec<&str> = code.split(|c: char| !(c.is_alphanumeric() || c == '_')).collect();
        let used = |n: &str| words.contains(&n);
        let known = |std: bool| {
            let mut v: Vec<String> =
                KNOWN.iter().filter(|(n, p)| used(n) && p.starts_with("std") == std).map(|(_, p)| p.to_string()).collect();
            v.sort_by_key(|p| key(p));
            v
        };
        let mut payload: Vec<(String, String)> = self.list.clone();
        payload.sort_by_key(|(p, _)| key(p));
        let payload: Vec<String> =
            payload.iter().map(|(p, n)| if p.rsplit("::").next() == Some(n) { p.clone() } else { format!("{p} as {n}") }).collect();
        [known(true), known(false), payload]
            .iter()
            .filter(|g| !g.is_empty())
            .map(|g| g.iter().map(|p| format!("use {p};\n")).collect::<String>())
            .collect::<Vec<_>>()
            .join("\n")
    }
}

/// The sort key of rustfmt for a use path: self and super first, then crate, then a path with a leading `::`, then the rest.
fn key(path: &str) -> (u8, Vec<String>) {
    let first = path.split("::").next().unwrap_or("");
    let class = match first {
        "self" => 0,
        "super" => 1,
        "crate" => 2,
        "" => 3,
        _ => 4,
    };
    (class, path.split("::").map(str::to_string).collect())
}

/// A doc comment: the text wrapped into lines of at most 100 characters.
pub fn doc(indent: &str, text: &str) -> String {
    let mut lines: Vec<String> = vec![];
    for w in text.split_whitespace() {
        match lines.last_mut() {
            Some(l) if indent.len() + 4 + l.len() + 1 + w.len() <= 100 => *l = format!("{l} {w}"),
            _ => lines.push(w.to_string()),
        }
    }
    lines.iter().map(|l| format!("{indent}/// {l}\n")).collect()
}
