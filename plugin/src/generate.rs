//! The whole run: request in, response out.

use crate::config::{self, Config};
use crate::emit::{
    Ctx, c_header, c_source, contract, cpp, cpp_service, go_service, kotlin, rust_service, table_c, table_cpp, table_go, table_kotlin,
    table_rust, table_swift,
};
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

/// Reads the parameters, link.yaml, the lock and the facts of a request and builds its Model.
fn build_model(req: &request::Request) -> Result<(opts::Opts, model::Model), Vec<String>> {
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
    Ok((o, m))
}

/// The Model of a serialized CodeGeneratorRequest, with nothing written: what the emitters read, for tests and for tools that
/// need the members of a service (model::members). The error is the list of errors a run would give.
pub fn model(input: &[u8]) -> Result<model::Model, Vec<String>> {
    match request::parse(input) {
        Ok(req) => build_model(&req).map(|(_, m)| m),
        Err(request::Error::Malformed(e) | request::Error::Unsupported(e)) => Err(vec![e]),
    }
}

/// The files of the table unit (generator.md 12.13.2), one set for the whole run, in the order of the targets.
fn table_unit(m: &model::Model, o: &opts::Opts) -> Vec<(String, String)> {
    let name = &m.table.name;
    let mut files = vec![];
    for t in &o.targets {
        match t.as_str() {
            "c" => {
                files.push((format!("{name}.table.h"), table_c::header(m)));
                files.push((format!("{name}.table.c"), table_c::source(m, name)));
            }
            "cpp" => files.push((format!("{name}.table.hpp"), table_cpp::header(m, o.role))),
            "kotlin" => files.push((m.table_kotlin_path(), table_kotlin::file(m))),
            "go" => files.push((m.table_go_path(), table_go::file(m))),
            "rust" => files.push((m.table_rust_path(), table_rust::file(m))),
            "swift" => files.push((crate::model::swift::table_path(m), table_swift::file(m))),
            _ => {}
        }
    }
    files
}

fn run(req: &request::Request) -> Result<Done, Vec<String>> {
    let (o, m) = build_model(req)?;
    let mut files = vec![];
    if o.api == opts::Api::Service {
        files.extend(table_unit(&m, &o));
    }
    let single = m.services.len() == 1;
    for (n, s) in m.services.iter().enumerate() {
        let stem = s.file_stem.clone();
        let ctx = Ctx { model: &m, svc: s, stem: &stem, opts: &o };
        for t in &o.targets {
            match t.as_str() {
                "c" => {
                    files.push((format!("{stem}.link.h"), c_header::header(&ctx)));
                    files.push((format!("{stem}.link.c"), c_source::source(&ctx)));
                    if o.api == opts::Api::Service {
                        files.extend(crate::emit::c_service::files(&ctx));
                    }
                }
                "cpp" => {
                    files.push((format!("{stem}.link.hpp"), cpp::header(&ctx)));
                    if o.api == opts::Api::Service {
                        files.push((format!("{stem}.{}.hpp", cpp_service::SERVICE_SUFFIX), cpp_service::file(&ctx)));
                    }
                }
                "kotlin" if o.api == opts::Api::Service => {
                    files.push((crate::model::kotlin::path(s), crate::emit::kotlin_service::file(&ctx)));
                }
                "kotlin" => files.push((crate::model::kotlin::path(s), kotlin::file(&ctx))),
                "go" => files.push((crate::model::go::path(s), go_service::file(&ctx))),
                "rust" => files.push((crate::model::rust::path(s), rust_service::file(&ctx))),
                "swift" => files.push((crate::model::swift::path(s), crate::emit::swift::file(&ctx))),
                "contract" if n == 0 => {
                    let name = if single { stem.clone() } else { "link".into() };
                    files.push((format!("{name}.link.json"), contract::contract(&ctx)));
                }
                _ => {}
            }
        }
    }
    if o.targets.iter().any(|t| t == "nanopb") {
        files.extend(crate::emit::nanopb_options::files(req, &m));
    }
    if o.lock_mode == LockMode::Update {
        files.push(("link.lock".into(), m.lock_text.clone()));
    }
    Ok((files, m.warnings))
}

/// The first edition the plugin reads: EDITION_PROTO2.
pub const MINIMUM_EDITION: u64 = 998;
/// The last edition the plugin reads: EDITION_2024.
pub const MAXIMUM_EDITION: u64 = 1001;

/// Writes supported_features (FEATURE_PROTO3_OPTIONAL | FEATURE_SUPPORTS_EDITIONS), minimum_edition and maximum_edition.
fn claim_editions(out: &mut Vec<u8>) {
    put_uint(out, 2, 3);
    put_uint(out, 3, MINIMUM_EDITION);
    put_uint(out, 4, MAXIMUM_EDITION);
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
    // The editions claim goes into every response, an error too: without it protoc says "has not been updated to support
    // editions" and hides the real error.
    match result {
        Err(errs) => {
            put_bytes(&mut out, 1, errs.join("\n").as_bytes());
            claim_editions(&mut out);
        }
        Ok((files, warnings)) => {
            warnings.iter().for_each(|w| eprintln!("protoc-gen-link: warning: {w}"));
            claim_editions(&mut out);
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
