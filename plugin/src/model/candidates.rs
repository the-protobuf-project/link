//! The candidates of a run: every method of the services to generate that is not skipped, with the rule of link.yaml applied.

use super::{Item, MessageRef, Service, Shape};
use crate::config::{Config, Kind};
use crate::facts::Facts;
use crate::model::sizes::Sizer;
use crate::names::snake;
use crate::request::Request;

/// The google.protobuf.Empty message: the usual reply of a topic.
pub const EMPTY: &str = "google.protobuf.Empty";

/// A live method before it has an id: its service (index in the list of services), the item, and the rule that matched.
pub struct Cand {
    /// Index of the service in the model.
    pub svc: usize,
    /// The item without id and position.
    pub item: Item,
    /// Index of the first matching method rule of link.yaml.
    pub rule: Option<usize>,
}

/// A payload type with its size from the sizer, and the file and package that declare it.
pub fn mref(req: &Request, sz: &mut Sizer, full: &str) -> MessageRef {
    let file = req.messages.iter().find(|m| m.full_name == full).map(|m| m.file.clone()).unwrap_or_default();
    let package = req.files.iter().find(|f| f.name == file).map(|f| f.package.clone()).unwrap_or_default();
    MessageRef { full_name: full.into(), file, package, max_size: sz.message(full), fixed: sz.fixed(full) }
}

/// True when the message is google.protobuf.Empty or has no fields: what a topic may name as its reply (generator.md 10.7).
fn no_fields(req: &Request, full: &str) -> bool {
    full == EMPTY || req.messages.iter().any(|m| m.full_name == full && m.fields.is_empty())
}

/// The checks of one method against link.yaml; the errors name the method. bad_reply is the reply of a topic that has fields.
fn check(
    name: &str,
    shape: Shape,
    kind: Kind,
    bad_reply: Option<&str>,
    d: &crate::config::KindDefaults,
    r: Option<&crate::config::MethodRule>,
    errs: &mut Vec<String>,
) {
    let topic = kind == Kind::Topic;
    if topic && shape.streams() {
        errs.push(format!("{name}: a streaming method cannot be a topic"));
    }
    if let (true, Some(out)) = (topic && !shape.streams(), bad_reply) {
        errs.push(format!("{name}: a topic must return {EMPTY} or a message with no fields, found {out}"));
    }
    let delivery = r.and_then(|r| r.delivery.clone()).unwrap_or(d.delivery.clone());
    let line = r.map_or(String::new(), |r| format!(" (link.yaml line {})", r.line));
    if !topic && delivery != "acknowledged" {
        errs.push(format!("{name}: a call must be acknowledged{line}"));
    }
    let channel = r.and_then(|r| r.channel).unwrap_or(d.channel);
    if !(1..=15).contains(&channel) {
        errs.push(format!("{name}: channel {channel} is not in 1..15 (channel 0 is Link's control channel)"));
    }
    let deadline = r.and_then(|r| r.deadline_ms).unwrap_or(d.deadline_ms);
    if !topic && !(1..=2097151).contains(&deadline) {
        errs.push(format!("{name}: deadline_ms {deadline} is not in 1..2097151"));
    }
}

/// The services of the files to generate and a candidate for each method that is not skipped; the third value marks the
/// method rules that matched. Errors of the methods are added to errs, in file order.
pub fn candidates(req: &Request, cfg: &Config, facts: &Facts, errs: &mut Vec<String>) -> (Vec<Service>, Vec<Cand>, Vec<bool>) {
    let (mut svcs, mut cands, mut used) = (vec![], vec![], vec![false; cfg.methods.len()]);
    let mut files: Vec<_> = req.files.iter().filter(|f| req.to_generate.contains(&f.name)).collect();
    files.sort_by(|a, b| a.name.cmp(&b.name));
    for s in files.iter().flat_map(|f| &f.services) {
        let full = format!("{}.{}", s.package, s.name);
        let rule = cfg.service(&full);
        let ns = rule.and_then(|r| r.cpp_namespace.clone()).unwrap_or_else(|| format!("{}::link", s.package.replace('.', "::")));
        svcs.push(Service {
            full_name: full.clone(),
            proto_name: s.name.clone(),
            name: snake(&s.name),
            package: s.package.clone(),
            file: s.file.clone(),
            doc: s.doc.clone(),
            c_prefix: rule.and_then(|r| r.c_prefix.clone()).unwrap_or(format!("{}_link", snake(&s.name))),
            cpp_namespace: ns,
            file_stem: String::new(),
            kotlin_package: String::new(),
            kotlin_name: String::new(),
            go_package: String::new(),
            go_pkg: String::new(),
            go_name: String::new(),
            swift_name: String::new(),
            rust: Default::default(),
            items: vec![],
        });
        for m in &s.methods {
            let name = format!("{full}.{}", m.name);
            let ri = cfg.method(&name);
            let r = ri.map(|i| &cfg.methods[i]);
            ri.iter().for_each(|&i| used[i] = true);
            let kind = r.and_then(|r| r.kind).unwrap_or(Kind::Call);
            if kind == Kind::Skip {
                continue;
            }
            let shape = Shape::of(m.client_streaming, m.server_streaming);
            let topic = kind == Kind::Topic && !shape.streams();
            let d = if topic { &cfg.topic } else { &cfg.call };
            check(&name, shape, kind, (!no_fields(req, &m.output)).then_some(m.output.as_str()), d, r, errs);
            let blank = MessageRef { full_name: String::new(), file: String::new(), package: String::new(), max_size: 0, fixed: false };
            let mut item = Item {
                position: 0,
                id: 0,
                kind: if topic {
                    "topic"
                } else if shape.streams() {
                    shape.word()
                } else {
                    "call"
                }
                .into(),
                shape,
                full_name: name,
                proto_name: m.name.clone(),
                name: snake(&m.name),
                doc: m.doc.clone(),
                direction: r.and_then(|r| r.direction.clone()).unwrap_or(d.direction.clone()),
                channel: r.and_then(|r| r.channel).unwrap_or(d.channel),
                delivery: r.and_then(|r| r.delivery.clone()).unwrap_or(d.delivery.clone()),
                deadline_ms: r.and_then(|r| r.deadline_ms).unwrap_or(d.deadline_ms),
                input: MessageRef { full_name: m.input.clone(), ..blank.clone() },
                output: MessageRef { full_name: m.output.clone(), ..blank },
                idempotent: m.idempotency > 0,
                read_only: m.idempotency == 1,
                method_class: super::hints::class(&m.name).into(),
                resource: None,
                derived: vec!["doc", "idempotent", "method_class", "read_only", "resource"],
            };
            facts.apply(&mut item);
            cands.push(Cand { svc: svcs.len() - 1, item, rule: ri });
        }
    }
    (svcs, cands, used)
}
