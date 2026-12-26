//! One service of a file descriptor: its methods, the options the plugin reads, and the first sentence of the comments.

use crate::request::{File, Method, Service};
use crate::wire::fields;
use std::collections::BTreeMap;

fn first_sentence(c: &str) -> String {
    let t = c.split_whitespace().collect::<Vec<_>>().join(" ");
    match t.find(". ") {
        Some(i) => t[..=i].to_string(),
        None => t,
    }
}

/// Reads a ServiceDescriptorProto; idx is its index in the file and c holds the comments by source path.
pub fn service(b: &[u8], f: &File, idx: u64, c: &BTreeMap<Vec<u64>, String>) -> Service {
    let doc = |p: Vec<u64>| c.get(&p).map(|s| first_sentence(s)).unwrap_or_default();
    let mut s = Service { name: String::new(), package: f.package.clone(), file: f.name.clone(), doc: doc(vec![6, idx]), methods: vec![] };
    for (n, v) in fields(b) {
        match n {
            1 => s.name = v.s(),
            2 => {
                let mut m = Method {
                    name: String::new(),
                    input: String::new(),
                    output: String::new(),
                    client_streaming: false,
                    server_streaming: false,
                    idempotency: 0,
                    doc: doc(vec![6, idx, 2, s.methods.len() as u64]),
                };
                for (n, x) in fields(v.b()) {
                    match n {
                        1 => m.name = x.s(),
                        2 => m.input = x.s().trim_start_matches('.').into(),
                        3 => m.output = x.s().trim_start_matches('.').into(),
                        4 => m.idempotency = fields(x.b()).find(|(n, _)| *n == 34).map_or(0, |(_, y)| y.u()),
                        5 => m.client_streaming = x.u() != 0,
                        6 => m.server_streaming = x.u() != 0,
                        _ => {}
                    }
                }
                s.methods.push(m);
            }
            _ => {}
        }
    }
    s
}
