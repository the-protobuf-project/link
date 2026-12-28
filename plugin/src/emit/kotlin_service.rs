//! Target kotlin under api=service (generator.md 12.5): one file per service with the object of its constants and `use`, the
//! codecs class and the service class. The numbers of the whole link are in the table unit (table_kotlin.rs), not here.

use super::kotlin::{describe, kdoc, member};
use super::kotlin_service_class::{class, ports};
use super::kotlin_service_codecs::{class as codecs, descriptor, type_params};
use super::kotlin_service_fmt::{bounded, codecs_name, generic, service_name};
use super::{Ctx, line as p};
use crate::model::Item;
use crate::names::upper;

/// The largest payload one side sends: requests and topics of its direction, replies of the calls the other side makes.
pub fn largest(items: &[Item], from: &str) -> u64 {
    let size = |i: &Item| match (i.direction == from, i.kind != "topic") {
        (true, _) => i.input.max_size,
        (false, true) => i.output.max_size,
        (false, false) => 0,
    };
    items.iter().map(size).max().unwrap_or(0)
}

/// The constants of the service: the two largest payloads, the stream window, and for every method its id, channel and, for a
/// call or a stream, its deadline, for an acknowledged topic its flag.
fn constants(ctx: &Ctx) -> Vec<String> {
    let s = ctx.svc;
    let window = u32::from(s.items.iter().any(Item::streams));
    let mut v = vec![
        member(
            "The largest payload the host sends, in bytes.",
            &format!("public const val HOST_TO_DEVICE_MAX_SIZE: Int = {}", largest(&s.items, "host_to_device")),
        ),
        member(
            "The largest payload the device sends, in bytes.",
            &format!("public const val DEVICE_TO_HOST_MAX_SIZE: Int = {}", largest(&s.items, "device_to_host")),
        ),
        member(
            "1 when a live method of this service streams, else 0; the table unit takes the largest.",
            &format!("public const val STREAM_WINDOW_NEEDED: Int = {window}"),
        ),
    ];
    for i in &s.items {
        let u = upper(&i.name);
        v.push(member(&describe(i), &format!("public const val {u}_ID: Int = {}", i.id)));
        v.push(member(&format!("The channel of {}.", i.proto_name), &format!("public const val {u}_CHANNEL: Int = {}", i.channel)));
        if i.kind != "topic" {
            let whole = if i.streams() { ": the whole call, the stream included" } else { "" };
            v.push(member(
                &format!("The default deadline of {} in ms{whole}.", i.proto_name),
                &format!("public const val {u}_DEADLINE_MS: Int = {}", i.deadline_ms),
            ));
        } else if i.delivery == "acknowledged" {
            v.push(member(
                &format!("{} is acknowledged: pass this as acknowledged to publish.", i.proto_name),
                &format!("public const val {u}_ACKNOWLEDGED: Boolean = true"),
            ));
        }
    }
    v
}

/// The factory: checks the table of the link and makes the service class.
fn factory(ctx: &Ctx) -> String {
    let (s, table) = (ctx.svc, &ctx.model.table.kotlin_name);
    let (tp, svc) = (type_params(ctx), service_name(s));
    let text =
        format!("The service object of {} over [link], which it borrows: it never closes it and sends nothing by itself.", s.full_name);
    let tags = [
        format!("@param link a link made with [{table}.config]"),
        "@param codecs the Topic and Method values over the codecs of the caller".to_string(),
        "@throws IllegalArgumentException when [link] was not made with the table of this run".to_string(),
    ];
    let head = if tp.is_empty() { "    public fun use(".to_string() } else { generic("    public fun ", "", &bounded(&tp), " use(") };
    let mut o = format!("{}\n{head}\n        link: Link,\n", kdoc("    ", &text, &tags));
    o.push_str(&generic("        codecs: ", &codecs_name(s), &tp, ","));
    o.push('\n');
    o.push_str(&generic("    ): ", &svc, &tp, " {"));
    o.push_str(&format!("\n        {table}.check(link)\n        return {svc}(link, codecs)\n    }}"));
    o
}

/// The imports of the file, sorted as ktlint wants them: java, javax and kotlin last.
fn imports(ctx: &Ctx) -> Vec<String> {
    let (s, t) = (ctx.svc, &ctx.model.table);
    let mut v = vec!["dev.tpp.link.Link".to_string()];
    if t.kotlin_package != s.kotlin_package {
        v.push(format!("{}.{}", t.kotlin_package, t.kotlin_name));
    }
    if !type_params(ctx).is_empty() {
        v.push("dev.tpp.link.Codec".into());
    }
    v.extend(s.items.iter().map(|i| format!("dev.tpp.link.{}", descriptor(i))));
    let ports = ports(ctx);
    v.extend(ports.iter().map(|p| format!("dev.tpp.link.ports.{p}")));
    let calls = |p: &String| !p.starts_with("Topic") && !p.ends_with("Callee");
    if ports.iter().any(calls) {
        v.push("kotlin.time.Duration.Companion.milliseconds".into());
    }
    v.sort();
    v.dedup();
    let key = |i: &String| i.starts_with("kotlin.");
    v.sort_by_key(key);
    v
}

/// The text of NAME.kt of a service under api=service.
pub fn file(ctx: &Ctx) -> String {
    let (s, obj) = (ctx.svc, &ctx.svc.kotlin_name);
    let mut o = String::new();
    p(&mut o, format!("// GENERATED by protoc-gen-link. DO NOT EDIT. Source: {}", s.file));
    p(&mut o, format!("package {}\n", s.kotlin_package));
    for i in imports(ctx) {
        p(&mut o, format!("import {i}"));
    }
    let about = if s.doc.is_empty() { String::new() } else { format!(" {}", s.doc.replace("*/", "* /").replace("/*", "/ *")) };
    let text = format!("The Link table of {}: ids, channels, deadlines and sizes.{about}", s.full_name);
    p(&mut o, format!("\n{}\npublic object {obj} {{", kdoc("", &text, &[])));
    let mut members = constants(ctx);
    members.push(factory(ctx));
    p(&mut o, members.join("\n\n"));
    p(&mut o, "}\n");
    o.push_str(&codecs(ctx));
    p(&mut o, "");
    o.push_str(&class(ctx));
    o
}
