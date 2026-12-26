//! link.yaml (generator.md 2.4): strict parsing and first-match rules.

use crate::glob::matches;
use crate::keys::ident;
use crate::yaml::{Node, V, parse as yaml};

/// What a method is.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Kind {
    /// A publish with no answer.
    Topic,
    /// A request with a reply.
    Call,
    /// Not in the table.
    Skip,
}

/// Defaults of one kind.
#[derive(Clone, Debug)]
pub struct KindDefaults {
    /// Channel.
    pub channel: u64,
    /// Direction: host_to_device or device_to_host.
    pub direction: String,
    /// Deadline of a call in ms.
    pub deadline_ms: u64,
    /// best_effort or acknowledged.
    pub delivery: String,
}

/// A rule for a service.
#[derive(Clone, Debug, Default)]
pub struct ServiceRule {
    /// Glob on the service full name.
    pub pat: String,
    /// C symbol prefix.
    pub c_prefix: Option<String>,
    /// C++ namespace a::b.
    pub cpp_namespace: Option<String>,
    /// Kotlin package a.b.c of the generated file.
    pub kotlin_package: Option<String>,
    /// Kotlin name of the object and the file: NAME is NAME.kt and the object NAME.
    pub kotlin_name: Option<String>,
}

/// A rule for methods; its line is kept for messages.
#[derive(Clone, Debug, Default)]
pub struct MethodRule {
    /// Line in link.yaml.
    pub line: usize,
    /// Glob on the method full name.
    pub pat: String,
    /// topic, call or skip.
    pub kind: Option<Kind>,
    /// Direction.
    pub direction: Option<String>,
    /// Channel.
    pub channel: Option<u64>,
    /// Delivery.
    pub delivery: Option<String>,
    /// Deadline in ms.
    pub deadline_ms: Option<u64>,
    /// The old full name.
    pub renamed_from: Option<String>,
}

/// The whole file.
#[derive(Clone, Debug)]
pub struct Config {
    /// Largest payload.
    pub max_message: u64,
    /// Defaults of calls.
    pub call: KindDefaults,
    /// Defaults of topics.
    pub topic: KindDefaults,
    /// Service rules in file order.
    pub services: Vec<ServiceRule>,
    /// Method rules in file order.
    pub methods: Vec<MethodRule>,
}

impl Default for Config {
    fn default() -> Config {
        let k = |c, d: &str, ms| KindDefaults { channel: c, direction: d.into(), deadline_ms: ms, delivery: String::new() };
        let (mut call, mut topic) = (k(2, "host_to_device", 5000), k(1, "device_to_host", 5000));
        (call.delivery, topic.delivery) = ("acknowledged".into(), "best_effort".into());
        Config { max_message: 1024, call, topic, services: vec![], methods: vec![] }
    }
}

fn keys(n: &Node, allowed: &[&str], ctx: &str) -> Result<(), String> {
    let V::Map(m) = &n.v else { return Err(format!("link.yaml line {}: {ctx} must be a map", n.line)) };
    for (k, v) in m {
        if !allowed.contains(&k.as_str()) {
            return Err(format!("link.yaml line {}: unknown key \"{k}\" in {ctx}", v.line));
        }
    }
    Ok(())
}

fn int(n: &Node, key: &str) -> Result<Option<u64>, String> {
    n.get(key)
        .map(|v| v.str().and_then(|s| s.parse().ok()).ok_or(format!("link.yaml line {}: {key} must be an integer", v.line)))
        .transpose()
}

fn text(n: &Node, key: &str, allowed: &[&str]) -> Result<Option<String>, String> {
    let Some(v) = n.get(key) else { return Ok(None) };
    let s = v.str().unwrap_or("");
    if !allowed.is_empty() && !allowed.contains(&s) {
        return Err(format!("link.yaml line {}: {key} must be one of {}, found \"{s}\"", v.line, allowed.join(", ")));
    }
    Ok(Some(s.to_string()))
}

fn kind_defaults(n: Option<&Node>, d: &mut KindDefaults, ctx: &str) -> Result<(), String> {
    let Some(n) = n else { return Ok(()) };
    keys(n, &["channel", "direction", "deadline_ms", "delivery"], ctx)?;
    d.channel = int(n, "channel")?.unwrap_or(d.channel);
    d.deadline_ms = int(n, "deadline_ms")?.unwrap_or(d.deadline_ms);
    d.direction = text(n, "direction", &["host_to_device", "device_to_host"])?.unwrap_or(d.direction.clone());
    d.delivery = text(n, "delivery", &["best_effort", "acknowledged"])?.unwrap_or(d.delivery.clone());
    Ok(())
}

/// Reads link.yaml text.
pub fn parse(src: &str) -> Result<Config, String> {
    let root = yaml(src).map_err(|e| format!("link.yaml {e}"))?;
    keys(&root, &["version", "max_message", "codec", "defaults", "services", "methods"], "the top level")?;
    if root.get("version").and_then(Node::str) != Some("v1") {
        return Err("link.yaml: version must be v1".into());
    }
    if let Some(c) = text(&root, "codec", &[])?
        && c != "protobuf"
    {
        return Err(format!("link.yaml: codec \"{c}\" is not supported; only protobuf in v1"));
    }
    let mut c = Config::default();
    c.max_message = int(&root, "max_message")?.unwrap_or(c.max_message);
    if let Some(d) = root.get("defaults") {
        keys(d, &["call", "topic"], "defaults")?;
        kind_defaults(d.get("call"), &mut c.call, "defaults.call")?;
        kind_defaults(d.get("topic"), &mut c.topic, "defaults.topic")?;
    }
    let list = |k: &str| match root.get(k).map(|n| &n.v) {
        Some(V::List(l)) => l.clone(),
        _ => vec![],
    };
    for (i, s) in list("services").iter().enumerate() {
        keys(s, &["match", "c_prefix", "cpp_namespace", "kotlin_package", "kotlin_name"], &format!("services[{i}]"))?;
        c.services.push(ServiceRule {
            pat: text(s, "match", &[])?.unwrap_or_default(),
            c_prefix: text(s, "c_prefix", &[])?,
            cpp_namespace: text(s, "cpp_namespace", &[])?,
            kotlin_package: ident(s, "kotlin_package", true)?,
            kotlin_name: ident(s, "kotlin_name", false)?,
        });
    }
    for (i, m) in list("methods").iter().enumerate() {
        let ctx = format!("methods[{i}]");
        keys(m, &["match", "kind", "direction", "channel", "delivery", "deadline_ms", "renamed_from"], &ctx)?;
        let kind = match text(m, "kind", &["topic", "call", "skip"])?.as_deref() {
            Some("topic") => Some(Kind::Topic),
            Some("call") => Some(Kind::Call),
            Some(_) => Some(Kind::Skip),
            None => None,
        };
        let pat = text(m, "match", &[])?.ok_or(format!("link.yaml line {}: {ctx} needs match", m.line))?;
        c.methods.push(MethodRule {
            line: m.line,
            pat,
            kind,
            direction: text(m, "direction", &["host_to_device", "device_to_host"])?,
            channel: int(m, "channel")?,
            delivery: text(m, "delivery", &["best_effort", "acknowledged"])?,
            deadline_ms: int(m, "deadline_ms")?,
            renamed_from: text(m, "renamed_from", &[])?,
        });
    }
    Ok(c)
}

impl Config {
    /// The first service rule that matches a service full name.
    pub fn service(&self, full: &str) -> Option<&ServiceRule> {
        self.services.iter().find(|r| matches(&r.pat, full))
    }
    /// The index of the first method rule that matches a method full name.
    pub fn method(&self, full: &str) -> Option<usize> {
        self.methods.iter().position(|r| matches(&r.pat, full))
    }
}
