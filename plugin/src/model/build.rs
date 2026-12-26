//! Builds the Model from the request, the config and the old lock.

use super::sizes::{Sizer, big_errors, note_big};
use super::{Item, MessageRef, Model, Service, schema};
use crate::config::{Config, Kind};
use crate::facts::Facts;
use crate::lock::assign::{Live, assign};
use crate::lock::{self, Entry, check};
use crate::names::snake;
use crate::opts::{LockMode, Opts};
use crate::request::Request;

const EMPTY: &str = "google.protobuf.Empty";

struct Cand {
    svc: usize,
    item: Item,
    rule: Option<usize>,
}

fn class(name: &str) -> &'static str {
    ["Get", "List", "Create", "Update", "Delete"]
        .iter()
        .zip(["get", "list", "create", "update", "delete"])
        .find(|(p, _)| name.starts_with(**p))
        .map_or("custom", |(_, c)| c)
}

fn mref(req: &Request, sz: &mut Sizer, full: &str) -> MessageRef {
    let file = req.messages.iter().find(|m| m.full_name == full).map(|m| m.file.clone()).unwrap_or_default();
    let package = req.files.iter().find(|f| f.name == file).map(|f| f.package.clone()).unwrap_or_default();
    MessageRef { full_name: full.into(), file, package, max_size: sz.message(full), fixed: sz.fixed(full) }
}

fn candidates(req: &Request, cfg: &Config, facts: &Facts, errs: &mut Vec<String>) -> (Vec<Service>, Vec<Cand>, Vec<bool>) {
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
            if m.client_streaming || m.server_streaming {
                let w = if m.server_streaming { "server_streaming" } else { "client_streaming" };
                errs.push(format!(
                    "{name}: streaming methods are not supported by Link v1 ({w}); use a topic with a unary method or mark it kind: skip"
                ));
                continue;
            }
            let (topic, d) = (kind == Kind::Topic, if kind == Kind::Topic { &cfg.topic } else { &cfg.call });
            let line = r.map_or(String::new(), |r| format!(" (link.yaml line {})", r.line));
            if topic && m.output != EMPTY {
                errs.push(format!("{name}: a topic must return {EMPTY}, found {}", m.output));
            }
            let delivery = r.and_then(|r| r.delivery.clone()).unwrap_or(d.delivery.clone());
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
            let blank = MessageRef { full_name: String::new(), file: String::new(), package: String::new(), max_size: 0, fixed: false };
            let mut item = Item {
                position: 0,
                id: 0,
                kind: if topic { "topic" } else { "call" }.into(),
                full_name: name,
                proto_name: m.name.clone(),
                name: snake(&m.name),
                doc: m.doc.clone(),
                direction: r.and_then(|r| r.direction.clone()).unwrap_or(d.direction.clone()),
                channel,
                delivery,
                deadline_ms: deadline,
                input: MessageRef { full_name: m.input.clone(), ..blank.clone() },
                output: MessageRef { full_name: m.output.clone(), ..blank },
                idempotent: m.idempotency > 0,
                read_only: m.idempotency == 1,
                method_class: class(&m.name).into(),
                resource: None,
                derived: vec!["doc", "idempotent", "method_class", "read_only", "resource"],
            };
            facts.apply(&mut item);
            cands.push(Cand { svc: svcs.len() - 1, item, rule: ri });
        }
    }
    (svcs, cands, used)
}

/// Builds the model; every error stops generation. old is the committed lock text, if any.
pub fn build(req: &Request, opts: &Opts, cfg: &Config, facts: &Facts, old: Option<&str>) -> Result<Model, Vec<String>> {
    let mut errs = vec![];
    let (mut svcs, mut cands, used) = candidates(req, cfg, facts, &mut errs);
    let mut warnings: Vec<String> = cfg
        .methods
        .iter()
        .zip(&used)
        .filter(|(_, u)| !**u)
        .map(|(r, _)| format!("link.yaml line {}: rule \"{}\" matches no method", r.line, r.pat))
        .collect();
    warnings.extend(cands.iter().filter_map(|c| super::hints::empty_call(&c.item, cfg)));
    let prev: Vec<Entry> = match old.map(lock::parse).transpose() {
        Ok(p) => p.unwrap_or_default(),
        Err(e) => return Err(vec![e]),
    };
    let mut sz = Sizer::new(&req.messages, &req.enums);
    let mut big = vec![];
    for c in &mut cands {
        let (i, o) = (c.item.input.full_name.clone(), c.item.output.full_name.clone());
        c.item.input = mref(req, &mut sz, &i);
        c.item.output = if c.item.kind == "topic" { MessageRef { max_size: 0, ..mref(req, &mut sz, &o) } } else { mref(req, &mut sz, &o) };
        for r in [&c.item.input, &c.item.output].iter().filter(|r| r.max_size > cfg.max_message) {
            note_big(&mut big, &r.full_name, r.max_size, &c.item.full_name);
        }
    }
    errs.extend(big_errors(&big, cfg.max_message));
    errs.extend(sz.errors.iter().cloned());
    let mut names = std::collections::BTreeMap::<String, String>::new();
    for c in &cands {
        let cn = format!("{}_{}", svcs[c.svc].c_prefix, c.item.name);
        if let Some(o) = names.insert(cn.clone(), c.item.full_name.clone()) {
            errs.push(format!("{cn}: produced by {o} and {}", c.item.full_name));
        }
    }
    let live: Vec<Live> = cands
        .iter()
        .map(|c| Live {
            name: c.item.full_name.clone(),
            kind: c.item.kind.clone(),
            input: c.item.input.full_name.clone(),
            output: c.item.output.full_name.clone(),
            renamed_from: c.rule.and_then(|r| cfg.methods[r].renamed_from.clone().map(|o| (o, cfg.methods[r].line))),
        })
        .collect();
    let (entries, w) = assign(&prev, &live).map_err(|e| {
        errs.push(e);
        errs.clone()
    })?;
    warnings.extend(w);
    let roots: Vec<String> = live.iter().flat_map(|l| [l.input.clone(), l.output.clone()]).collect();
    let schema_text = schema::text(req, &roots).map_err(|e| {
        errs.push(e);
        errs.clone()
    });
    let lock_text = lock::render(&entries);
    if opts.lock_mode == LockMode::Check && errs.is_empty() {
        errs.extend(check::stale(old, &prev, &entries));
    }
    if !errs.is_empty() {
        return Err(errs);
    }
    for c in &mut cands {
        let Some(e) = entries.iter().find(|e| !e.removed && e.name == c.item.full_name) else {
            return Err(vec![format!("{}: internal error: the lock assignment has no live entry for this method", c.item.full_name)]);
        };
        (c.item.id, c.item.position) = (e.id, e.id - lock::FIRST_ID + 1);
    }
    let channels_needed = cands.iter().map(|c| c.item.channel + 1).max().unwrap_or(1);
    for c in cands {
        svcs[c.svc].items.push(c.item);
    }
    let digests = lock::chain(entries.iter().map(|e| e.hash));
    Ok(Model {
        services: svcs,
        entries,
        digests,
        schema: crate::digest::schema(&schema_text?),
        channels_needed,
        max_message: cfg.max_message,
        warnings,
        lock_text,
        facts: facts.present,
    })
}
