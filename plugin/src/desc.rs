//! Messages, fields and enums of the request, with editions resolved and buf.validate bounds read.

use crate::feat::Feat;
use crate::rules::{Bounds, parse_rules};
use crate::wire::fields;

/// One field with everything the digest and the size need.
#[derive(Clone, Debug)]
pub struct Field {
    /// Field name.
    pub name: String,
    /// Field number.
    pub number: u32,
    /// singular, optional, repeated or map.
    pub card: &'static str,
    /// The type string: int32, string, message, enum, ...; for a map the type of the value.
    pub ty: String,
    /// Full name of a message or enum type (no leading dot), else empty; for a map the value's.
    pub type_name: String,
    /// The key type of a map, else empty.
    pub map_key: String,
    /// Group or delimited message encoding.
    pub delimited: bool,
    /// A repeated scalar written one tag per element.
    pub expanded: bool,
    /// A required field.
    pub required: bool,
    /// Index of the real oneof this field is in, if any.
    pub oneof: Option<u64>,
    /// Bounds from buf.validate.
    pub bounds: Bounds,
}

/// A message, nested ones included as separate entries.
#[derive(Clone, Debug)]
pub struct Message {
    /// Full name without a leading dot.
    pub full_name: String,
    /// The proto file that declares it.
    pub file: String,
    /// True for the synthetic entry message of a map.
    pub map_entry: bool,
    /// Fields in declaration order.
    pub fields: Vec<Field>,
}

/// An enum.
#[derive(Clone, Debug)]
pub struct Enum {
    /// Full name without a leading dot.
    pub full_name: String,
    /// True when the enum is closed.
    pub closed: bool,
    /// Distinct value numbers, ascending.
    pub values: Vec<i32>,
}

const TYPES: [&str; 19] = [
    "", "double", "float", "int64", "uint64", "int32", "fixed64", "fixed32", "bool", "string", "message", "message", "bytes", "uint32",
    "enum", "sfixed32", "sfixed64", "sint32", "sint64",
];

fn field(b: &[u8], feat: Feat) -> Result<Field, String> {
    let mut f = Field {
        name: String::new(),
        number: 0,
        card: "singular",
        ty: String::new(),
        type_name: String::new(),
        map_key: String::new(),
        delimited: false,
        expanded: false,
        required: false,
        oneof: None,
        bounds: Bounds::default(),
    };
    let (mut label, mut ty, mut p3opt, mut opts) = (1, 0, false, &[][..]);
    for (n, v) in fields(b) {
        match n {
            1 => f.name = v.s(),
            3 => f.number = v.u() as u32,
            4 => label = v.u(),
            5 => ty = v.u() as usize,
            6 => f.type_name = v.s().trim_start_matches('.').to_string(),
            8 => opts = v.b(),
            9 => f.oneof = Some(v.u()),
            17 => p3opt = v.u() != 0,
            _ => {}
        }
    }
    if ty == 0 || ty >= TYPES.len() {
        return Err(format!("{}: unknown field type {ty}", f.name));
    }
    f.ty = TYPES[ty].to_string();
    let feat = feat.from_options(opts, 21);
    let mut packed = feat.packed;
    for (n, v) in fields(opts) {
        match n {
            2 => packed = v.u() != 0,
            1159 => f.bounds = parse_rules(v.b()),
            _ => {}
        }
    }
    f.delimited = ty == 10 || (ty == 11 && feat.delimited);
    f.required = label == 2 || feat.presence == 3;
    let scalar = !matches!(f.ty.as_str(), "string" | "bytes" | "message");
    f.expanded = label == 3 && scalar && !packed;
    if p3opt {
        f.oneof = None;
    }
    let explicit = p3opt || f.oneof.is_some() || f.ty == "message" || feat.presence == 1;
    f.card = match (label == 3, f.required, explicit) {
        (true, _, _) => "repeated",
        (_, true, _) | (_, _, false) => "singular",
        _ => "optional",
    };
    Ok(f)
}

/// Reads a message and its nested messages and enums into the lists.
pub fn message(b: &[u8], prefix: &str, file: &str, feat: Feat, msgs: &mut Vec<Message>, enums: &mut Vec<Enum>) -> Result<(), String> {
    let name = fields(b).find(|(n, _)| *n == 1).map(|(_, v)| v.s()).unwrap_or_default();
    let full = format!("{prefix}.{name}");
    let opts = fields(b).find(|(n, _)| *n == 7).map(|(_, v)| v.b()).unwrap_or(&[]);
    let feat = feat.from_options(opts, 12);
    let map_entry = fields(opts).any(|(n, v)| n == 7 && v.u() != 0);
    let mut m = Message { full_name: full.trim_start_matches('.').to_string(), file: file.to_string(), map_entry, fields: vec![] };
    for (n, v) in fields(b) {
        match n {
            2 => m.fields.push(field(v.b(), feat).map_err(|e| format!("{}: {e}", m.full_name))?),
            3 => message(v.b(), &full, file, feat, msgs, enums)?,
            4 => enums.push(enumeration(v.b(), &full, feat)),
            _ => {}
        }
    }
    msgs.push(m);
    Ok(())
}

/// Reads an enum.
pub fn enumeration(b: &[u8], prefix: &str, mut feat: Feat) -> Enum {
    let mut e = Enum { full_name: String::new(), closed: false, values: vec![] };
    let mut name = String::new();
    for (n, v) in fields(b) {
        match n {
            1 => name = v.s(),
            2 => e.values.extend(fields(v.b()).filter(|(n, _)| *n == 2).map(|(_, x)| x.u() as i32)),
            3 => feat = feat.from_options(v.b(), 7),
            _ => {}
        }
    }
    e.closed = !feat.enum_open;
    e.values.sort_unstable();
    e.values.dedup();
    e.full_name = format!("{prefix}.{name}").trim_start_matches('.').to_string();
    e
}
