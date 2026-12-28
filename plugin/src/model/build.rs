//! Builds the Model from the request, the config and the old lock.

use super::candidates::{candidates, mref};
use super::sizes::{Sizer, big_errors, note_big};
use super::{Item, MessageRef, Model, schema, services};
use crate::config::Config;
use crate::facts::Facts;
use crate::lock::assign::{Live, assign};
use crate::lock::{self, Entry, check};
use crate::opts::{Api, LockMode, Opts};
use crate::request::Request;

/// Builds the model; every error stops generation. old is the committed lock text, if any.
pub fn build(req: &Request, opts: &Opts, cfg: &Config, facts: &Facts, old: Option<&str>) -> Result<Model, Vec<String>> {
    let mut errs = vec![];
    let (mut svcs, mut cands, used) = candidates(req, cfg, facts, &mut errs);
    let single = svcs.len() == 1;
    for s in &mut svcs {
        let dir = s.file.rfind('/').map_or(String::new(), |i| s.file[..=i].to_string());
        // With several services the name is snake_case under api=flat (the files of before the service API keep their names) and
        // the name as written under api=service, as generator.md 2.4 and 7 say.
        let name = if opts.api == Api::Service { &s.proto_name } else { &s.name };
        let default = if single { s.file.trim_end_matches(".proto").to_string() } else { format!("{dir}{name}") };
        s.file_stem = cfg.service(&s.full_name).and_then(|r| r.file_stem.clone()).unwrap_or(default);
    }
    let mut warnings: Vec<String> = cfg
        .methods
        .iter()
        .zip(&used)
        .filter(|(_, u)| !**u)
        .map(|(r, _)| format!("link.yaml line {}: rule \"{}\" matches no method", r.line, r.pat))
        .collect();
    warnings.extend(cands.iter().filter_map(|c| super::hints::empty_call(&c.item, cfg)));
    warnings.extend(super::hints::shared_channels(&cands.iter().map(|c| &c.item).collect::<Vec<_>>()));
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
    let by_svc: Vec<Vec<&Item>> = (0..svcs.len()).map(|s| cands.iter().filter(|c| c.svc == s).map(|c| &c.item).collect()).collect();
    errs.extend(services::clashes(&svcs, &by_svc, cfg, opts));
    errs.extend(super::cpp_names::clashes(&svcs, &by_svc, opts));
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
    let with_methods: Vec<&str> = (0..svcs.len()).filter(|s| !by_svc[*s].is_empty()).map(|s| svcs[s].full_name.as_str()).collect();
    let (gone, notes) = services::removals(req, cfg, &with_methods, &prev, &entries);
    errs.extend(gone);
    warnings.extend(notes);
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
    let schema = crate::digest::schema(&schema_text?);
    let table = super::table::build(&svcs, &entries, &digests, schema, channels_needed, cfg, opts);
    let mut model = Model {
        services: svcs,
        entries,
        digests,
        schema,
        channels_needed,
        table,
        go_types: Default::default(),
        max_message: cfg.max_message,
        warnings,
        lock_text,
        facts: facts.present,
    };
    let clashes = super::unit_names::clashes(&model, opts);
    if !clashes.is_empty() {
        return Err(clashes);
    }
    super::kotlin::finish(&mut model, cfg, opts)?;
    super::go::finish(&mut model, req, cfg, opts)?;
    super::rust::finish(&mut model, cfg, opts)?;
    super::swift::finish(&mut model, cfg, opts)?;
    Ok(model)
}
