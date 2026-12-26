//! The whole run: request in, response out.

use crate::config::{self, Config};
use crate::emit::{Ctx, c_header, c_source, contract, cpp, kotlin};
use crate::facts::{self, Facts};
use crate::model;
use crate::opts::{self, LockMode};
use crate::request;
use crate::wire::{put_bytes, put_uint};

fn read(path: &str) -> Result<Option<String>, String> {
    match std::fs::read_to_string(path) {
        Ok(t) => Ok(Some(t)),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(format!("{path}: {e}")),
    }
}

/// Output files (name, content) and warnings.
type Done = (Vec<(String, String)>, Vec<String>);

fn run(req: &request::Request) -> Result<Done, Vec<String>> {
    let o = opts::parse(&req.parameter).map_err(|e| vec![format!("protoc-gen-link: {e}")])?;
    let cfg = match &o.config {
        Some(p) => config::parse(&read(p).map_err(|e| vec![e])?.ok_or(vec![format!("{p}: no such file")])?).map_err(|e| vec![e])?,
        None => Config::default(),
    };
    let lock = match &o.lock {
        Some(p) => read(p).map_err(|e| vec![e])?,
        None => None,
    };
    let facts = match o.facts.as_deref() {
        None => Facts::default(),
        Some("context") => req
            .context
            .as_deref()
            .ok_or("protoc-gen-link: facts=context, but the request has no kiln Context (run under kiln)")
            .map_err(|e| vec![e.to_string()])
            .and_then(|c| facts::from_context(c).map_err(|e| vec![format!("protoc-gen-link: {e}")]))?,
        Some(p) => {
            let text = read(p).map_err(|e| vec![e])?.ok_or_else(|| vec![format!("{p}: no such file")])?;
            facts::parse(&text).map_err(|e| vec![format!("{p}: {e}")])?
        }
    };
    let m = model::build(req, &o, &cfg, &facts, lock.as_deref())?;
    let mut files = vec![];
    let single = m.services.len() == 1;
    for s in &m.services {
        let dir = s.file.rfind('/').map_or(String::new(), |i| s.file[..=i].to_string());
        let stem = if single { s.file.trim_end_matches(".proto").to_string() } else { format!("{dir}{}", s.name) };
        let ctx = Ctx { model: &m, svc: s, stem: &stem, opts: &o };
        for t in &o.targets {
            match t.as_str() {
                "c" => {
                    files.push((format!("{stem}.link.h"), c_header::header(&ctx)));
                    files.push((format!("{stem}.link.c"), c_source::source(&ctx)));
                }
                "cpp" => files.push((format!("{stem}.link.hpp"), cpp::header(&ctx))),
                "kotlin" => files.push((crate::model::kotlin::path(s), kotlin::file(&ctx))),
                "contract" if s.name == m.services[0].name => {
                    let name = if single { stem.clone() } else { "link".into() };
                    files.push((format!("{name}.link.json"), contract::contract(&ctx)));
                }
                _ => {}
            }
        }
    }
    if o.lock_mode == LockMode::Update {
        files.push(("link.lock".into(), m.lock_text.clone()));
    }
    Ok((files, m.warnings))
}

/// Runs the plugin on a serialized CodeGeneratorRequest; returns a serialized CodeGeneratorResponse.
/// The error is for an input that is not a request at all (see [`request::Error::Malformed`]): there is no response
/// to write, so the caller reports it on stderr and exits with 1. Every other failure is in the response.
pub fn generate(input: &[u8]) -> Result<Vec<u8>, String> {
    let mut out = vec![];
    let result = match request::parse(input) {
        Err(request::Error::Malformed(e)) => return Err(e),
        Err(request::Error::Unsupported(e)) => Err(vec![e]),
        Ok(req) => run(&req),
    };
    match result {
        Err(errs) => put_bytes(&mut out, 1, errs.join("\n").as_bytes()),
        Ok((files, warnings)) => {
            warnings.iter().for_each(|w| eprintln!("protoc-gen-link: warning: {w}"));
            put_uint(&mut out, 2, 3);
            put_uint(&mut out, 3, 998);
            put_uint(&mut out, 4, 1001);
            for (name, content) in files {
                let mut f = vec![];
                put_bytes(&mut f, 1, name.as_bytes());
                put_bytes(&mut f, 15, content.as_bytes());
                put_bytes(&mut out, 15, &f);
            }
        }
    }
    Ok(out)
}
