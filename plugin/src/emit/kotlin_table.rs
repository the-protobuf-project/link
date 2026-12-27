//! Target kotlin, the table object: constants, digests, sizes and the LinkConfig function.

use super::kotlin::{describe, member};
use super::{Ctx, lit};
use crate::digest::as_u32;
use crate::model::Item;
use crate::names::upper;

fn digests(ctx: &Ctx) -> String {
    let ds: Vec<String> = ctx.model.digests.iter().map(|d| lit(as_u32(*d))).collect();
    let docs = "d(0)..d(n): the digests of the table prefixes; LinkConfig.namesDigests (spec 9.3).";
    if ds.join(", ").len() <= 59 {
        return member(docs, &format!("public val NAMES_DIGESTS: List<UInt> = listOf({})", ds.join(", ")));
    }
    let lines: Vec<String> = ds.iter().map(|d| format!("            {d},")).collect();
    member(docs, &format!("public val NAMES_DIGESTS: List<UInt> =\n        listOf(\n{}\n        )", lines.join("\n")))
}

/// The largest payload one side sends: requests and topics of its direction, replies of the calls the other side makes.
fn largest(items: &[Item], from: &str) -> u64 {
    let sizes = items.iter().map(|i| {
        if i.direction == from {
            i.input.max_size
        } else if i.kind != "topic" {
            i.output.max_size
        } else {
            0
        }
    });
    sizes.max().unwrap_or(0)
}

/// The members of the table object, each with its KDoc, without the blank lines between them.
pub fn constants(ctx: &Ctx) -> Vec<String> {
    let (s, m) = (ctx.svc, ctx.model);
    let n = m.digests.len() - 1;
    let (h2d, d2h) = (largest(&s.items, "host_to_device"), largest(&s.items, "device_to_host"));
    let mut v = vec![
        member(
            "The entries of the table, removed ones included (n); LinkConfig.namesCount.",
            &format!("public const val NAMES_COUNT: Int = {n}"),
        ),
        digests(ctx),
        member(
            "The digest of the payload schemas; LinkConfig.schemaDigest.",
            &format!("public const val SCHEMA_DIGEST: UInt = {}", lit(as_u32(m.schema))),
        ),
        member(
            "The channels the table uses: the highest channel plus one.",
            &format!("public const val CHANNELS_NEEDED: Int = {}", m.channels_needed),
        ),
        member("The largest payload the host sends, in bytes.", &format!("public const val HOST_TO_DEVICE_MAX_SIZE: Int = {h2d}")),
        member("The largest payload the device sends, in bytes.", &format!("public const val DEVICE_TO_HOST_MAX_SIZE: Int = {d2h}")),
        member(
            "The largest payload in either direction, at least 1; LinkConfig.maxMessage.",
            &format!("public const val MAX_MESSAGE: Int = {}", h2d.max(d2h).max(1)),
        ),
    ];
    let ret: Vec<u32> = m.entries.iter().filter(|e| e.removed).map(|e| e.id).collect();
    // A constant for each id: detekt takes a number inside listOf for a magic number, and a const declaration for none.
    for id in &ret {
        v.push(member(
            &format!("The id {id} belongs to a removed entry: never reused, and Link answers it UNKNOWN_ID."),
            &format!("public const val RETIRED_ID_{id}: Int = {id}"),
        ));
    }
    let list = if ret.is_empty() {
        "emptyList()".to_string()
    } else {
        format!("listOf({})", ret.iter().map(|id| format!("RETIRED_ID_{id}")).collect::<Vec<_>>().join(", "))
    };
    v.push(member(
        "The ids of the removed entries; the table keeps them so that an id is never reused.",
        &format!("public val RETIRED: List<Int> = {list}"),
    ));
    for i in &s.items {
        let u = upper(&i.name);
        v.push(member(&describe(i), &format!("public const val {u}_ID: Int = {}", i.id)));
        if i.streams() {
            continue;
        }
        v.push(member(&format!("The channel of {}.", i.proto_name), &format!("public const val {u}_CHANNEL: Int = {}", i.channel)));
        if i.kind == "call" {
            v.push(member(
                &format!("The default deadline of {} in ms.", i.proto_name),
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

/// The config function of the table object.
pub fn config() -> String {
    config_with(&[])
}

/// The config function with more settings than the flat object has; each of extra is one more argument of copy.
pub fn config_with(extra: &[&str]) -> String {
    let docs = "[base] with the settings that depend on this table: channels, largest payload, names and schema digests, codec. The caller sets the rest (packet size, timers, slots).";
    let body = [
        "channels = maxOf(base.channels, CHANNELS_NEEDED)",
        "maxMessage = MAX_MESSAGE",
        "namesCount = NAMES_COUNT",
        "namesDigests = NAMES_DIGESTS",
        "schemaDigest = SCHEMA_DIGEST",
        "codecs = listOf(1)",
    ];
    let args: Vec<String> = body.iter().chain(extra).map(|b| format!("            {b},")).collect();
    member(
        docs,
        &format!("public fun config(base: LinkConfig = LinkConfig()): LinkConfig =\n        base.copy(\n{}\n        )", args.join("\n")),
    )
}
