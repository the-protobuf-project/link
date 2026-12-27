//! Kotlin names of a run (generator.md section 7.4): package, object and file of each service, and the checks only the
//! kotlin target needs. Nothing here runs unless the target kotlin is on.

use super::{Model, Service};
use crate::config::Config;
use crate::emit::{codec_msgs, size_msgs};
use crate::model::Item;
use crate::names::{is_kt_keyword, lower_camel, short};
use crate::opts::{Api, Opts};
use std::collections::BTreeMap;

/// The largest payload that LinkConfig.maxMessage accepts.
pub const MAX_MESSAGE_LIMIT: u64 = 65535;

/// The Kotlin type parameter of a payload message: T and its name (TReading), so it never hides Topic or Codec.
pub fn type_param(full: &str, package: &str) -> String {
    format!("T{}", short(full, package))
}

/// The constructor parameter of the codec of a payload message (readingCodec).
pub fn codec_param(full: &str, package: &str) -> String {
    format!("{}Codec", lower_camel(&short(full, package)))
}

/// The output path of a service: the package as directories, then the name and .kt.
pub fn path(s: &Service) -> String {
    format!("{}/{}.kt", s.kotlin_package.replace('.', "/"), s.kotlin_name)
}

/// The member of the codecs class for an item: its name with the first letter in lower case (setInterval); a Kotlin keyword
/// (object) gets the kind after it (objectMethod), since backticks fail the repository's ktlint and detekt rules.
pub fn member(i: &Item) -> String {
    let n = lower_camel(&i.proto_name);
    if is_kt_keyword(&n) { format!("{n}{}", if i.kind == "topic" { "Topic" } else { "Method" }) } else { n }
}

/// Sets the Kotlin names of every service and checks them; every error names the service.
pub fn finish(m: &mut Model, cfg: &Config, opts: &Opts) -> Result<(), Vec<String>> {
    if !opts.targets.iter().any(|t| t == "kotlin") {
        return Ok(());
    }
    let mut errs = vec![];
    let mut files = BTreeMap::<String, String>::new();
    if opts.api == Api::Service {
        let t = &m.table;
        if let Some(k) = t.kotlin_package.split('.').chain([t.kotlin_name.as_str()]).find(|w| is_kt_keyword(w)) {
            errs.push(format!(
                "the table unit: kotlin: \"{k}\" is a Kotlin keyword and cannot be part of a package or a name; set table.kotlin_package or table.kotlin_name in link.yaml"
            ));
        }
        files.insert(format!("{}/{}.kt", t.kotlin_package.replace('.', "/"), t.kotlin_name), "the table unit".into());
    }
    for s in &mut m.services {
        let rule = cfg.service(&s.full_name);
        let default = if s.package.is_empty() { "link".to_string() } else { format!("{}.link", s.package) };
        s.kotlin_package = rule.and_then(|r| r.kotlin_package.clone()).unwrap_or(default);
        s.kotlin_name = rule.and_then(|r| r.kotlin_name.clone()).unwrap_or_else(|| format!("{}Link", s.proto_name));
        let words = s.kotlin_package.split('.').chain([s.kotlin_name.as_str()]);
        if let Some(k) = words.clone().find(|w| is_kt_keyword(w)) {
            errs.push(format!("{}: kotlin: \"{k}\" is a Kotlin keyword and cannot be part of a package or a name; set kotlin_package or kotlin_name for this service in link.yaml", s.full_name));
        }
        if let Some(o) = files.insert(path(s), s.full_name.clone()) {
            errs.push(format!(
                "{}: kotlin file {} is also the file of {o}; set kotlin_package or kotlin_name for one of them in link.yaml",
                s.full_name,
                path(s)
            ));
        }
    }
    for s in &m.services {
        // The service API has a member for a stream too, so its payloads count: the flat layer has no codec for them.
        let (msgs, members): (_, Vec<&Item>) = match opts.api {
            Api::Service => (size_msgs(s), s.items.iter().collect()),
            Api::Flat => (codec_msgs(s), s.items.iter().filter(|i| !i.streams()).collect()),
        };
        for (n, a) in msgs.iter().enumerate() {
            if msgs[..n].iter().any(|b| short(&b.full_name, &b.package) == short(&a.full_name, &a.package)) {
                errs.push(format!("{}: kotlin: two payload types are both called {}", s.full_name, short(&a.full_name, &a.package)));
            }
        }
        let params: Vec<String> = msgs.iter().map(|c| codec_param(&c.full_name, &c.package)).collect();
        for i in members {
            let name = member(i);
            if params.contains(&name) {
                errs.push(format!("{}: kotlin: the member {name} of the codecs class has the name of a codec parameter", i.full_name));
            }
        }
        let biggest = s.items.iter().flat_map(|i| [i.input.max_size, i.output.max_size]).max().unwrap_or(0);
        if biggest > MAX_MESSAGE_LIMIT {
            let l = MAX_MESSAGE_LIMIT;
            errs.push(format!("{}: kotlin: a payload can be {biggest} bytes, LinkConfig.maxMessage is at most {l}", s.full_name));
        }
    }
    if errs.is_empty() { Ok(()) } else { Err(errs) }
}
