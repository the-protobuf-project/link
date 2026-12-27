//! Target contract: NAME.link.json, the resolved Model with sorted keys and 2-space indent.

use super::Ctx;
use crate::digest::{as_u32, hex};
use crate::model::{Item, MessageRef};

/// A JSON string with the escapes JSON needs.
pub fn q(s: &str) -> String {
    let mut o = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o + "\""
}

fn msg(m: &MessageRef) -> String {
    format!("{{\"file\": {}, \"fixed\": {}, \"full_name\": {}, \"max_size\": {}}}", q(&m.file), m.fixed, q(&m.full_name), m.max_size)
}

fn item(i: &Item, ind: &str) -> String {
    let f = |k: &str, v: String| format!("{ind}  \"{k}\": {v}");
    let rows = [
        f("channel", i.channel.to_string()),
        f("deadline_ms", i.deadline_ms.to_string()),
        f("delivery", q(&i.delivery)),
        f("derived", format!("[{}]", i.derived.iter().map(|d| q(d)).collect::<Vec<_>>().join(", "))),
        f("direction", q(&i.direction)),
        f("doc", q(&i.doc)),
        f("full_name", q(&i.full_name)),
        f("id", i.id.to_string()),
        f("idempotent", i.idempotent.to_string()),
        f("input", msg(&i.input)),
        f("kind", q(&i.kind)),
        f("method_class", q(&i.method_class)),
        f("name", q(&i.name)),
        f("output", msg(&i.output)),
        f("position", i.position.to_string()),
        f("read_only", i.read_only.to_string()),
        f("resource", i.resource.as_deref().map_or("null".into(), q)),
    ];
    format!("{ind}{{\n{}\n{ind}}}", rows.join(",\n"))
}

/// The text of the contract file: every service of the model.
pub fn contract(ctx: &Ctx) -> String {
    let m = ctx.model;
    let digests: Vec<String> = m.digests.iter().map(|d| format!("      {}", q(&hex(*d)))).collect();
    let entries: Vec<String> = m
        .entries
        .iter()
        .map(|e| {
            let mut r = vec![
                format!("      \"digest\": {}", q(&hex(e.digest))),
                format!("      \"hash\": {}", q(&hex(e.hash))),
                format!("      \"id\": {}", e.id),
                format!("      \"input\": {}", q(&e.input)),
                format!("      \"kind\": {}", q(&e.kind)),
                format!("      \"name\": {}", q(&e.name)),
                format!("      \"output\": {}", q(&e.output)),
                format!("      \"removed\": {}", e.removed),
            ];
            if let Some(c) = &e.created_as {
                r.insert(0, format!("      \"created_as\": {}", q(c)));
            }
            format!("    {{\n{}\n    }}", r.join(",\n"))
        })
        .collect();
    let svcs: Vec<String> = m.services.iter().map(|s| {
        let items: Vec<String> = s.items.iter().map(|i| item(i, "        ")).collect();
        format!("    {{\n      \"c_prefix\": {},\n      \"cpp_namespace\": {},\n      \"doc\": {},\n      \"file\": {},\n      \"full_name\": {},\n      \"items\": [\n{}\n      ],\n      \"name\": {},\n      \"package\": {}\n    }}",
            q(&s.c_prefix), q(&s.cpp_namespace), q(&s.doc), q(&s.file), q(&s.full_name), items.join(",\n"), q(&s.name), q(&s.package))
    }).collect();
    let window = if ctx.opts.api == crate::opts::Api::Service {
        format!(",\n  \"stream_window_needed\": {}", m.table.stream_window_needed)
    } else {
        String::new()
    };
    let list = |v: Vec<String>, pad: &str| if v.is_empty() { "[]".to_string() } else { format!("[\n{}\n{pad}]", v.join(",\n")) };
    format!(
        "{{\n  \"channels_needed\": {},\n  \"digests\": {},\n  \"entries\": {},\n  \"facts\": {},\n  \"max_message\": {},\n  \"schema_digest\": {{\"hex\": {}, \"u32\": {}}},\n  \"services\": {}{}\n}}\n",
        m.channels_needed,
        list(digests, "  "),
        list(entries, "  "),
        q(if m.facts { crate::facts::FORMAT } else { "none" }),
        m.max_message,
        q(&hex(m.schema)),
        as_u32(m.schema),
        list(svcs, "  "),
        window
    )
}
