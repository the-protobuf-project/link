//! Largest encoded size of a message (generator.md section 8), from buf.validate bounds.

use crate::desc::{Enum, Field, Message};
use crate::rules::Bounds;
use crate::wire::varint_len;
use std::collections::HashMap;

/// Computes sizes and collects the errors of unbounded fields and recursion.
pub struct Sizer<'a> {
    msgs: HashMap<&'a str, &'a Message>,
    enums: HashMap<&'a str, &'a Enum>,
    cache: HashMap<String, u64>,
    stack: Vec<String>,
    /// The errors found, each naming file, message and field.
    pub errors: Vec<String>,
}

fn zz(x: i128) -> u64 {
    (if x >= 0 { 2 * x } else { -2 * x - 1 }) as u64
}

/// The largest number of bytes of a string or bytes value: the bytes bound if given, else for a string the character bound x 4
/// (UTF-8). None when there is no bound. The size and the nanopb options of generator.md section 8 both read it.
pub fn byte_bound(ty: &str, b: &Bounds) -> Option<u64> {
    b.bytes.or(if ty == "string" { b.length.map(|l| l * 4) } else { None })
}

fn scalar(ty: &str, b: &Bounds) -> Option<u64> {
    Some(match ty {
        "bool" => 1,
        "fixed32" | "sfixed32" | "float" => 4,
        "fixed64" | "sfixed64" | "double" => 8,
        "int32" | "int64" => match (b.lo, b.hi) {
            (Some(lo), Some(hi)) if lo >= 0 => varint_len(hi as u64),
            _ => 10,
        },
        "uint32" | "uint64" => b.hi.map_or(if ty == "uint32" { 5 } else { 10 }, |h| varint_len(h as u64)),
        "sint32" | "sint64" => match (b.lo, b.hi) {
            (Some(lo), Some(hi)) => varint_len(zz(lo).max(zz(hi))),
            _ => {
                if ty == "sint32" {
                    5
                } else {
                    10
                }
            }
        },
        _ => return None,
    })
}

impl<'a> Sizer<'a> {
    /// A sizer over the messages and enums of the request.
    pub fn new(msgs: &'a [Message], enums: &'a [Enum]) -> Self {
        Sizer {
            msgs: msgs.iter().map(|m| (m.full_name.as_str(), m)).collect(),
            enums: enums.iter().map(|e| (e.full_name.as_str(), e)).collect(),
            cache: HashMap::new(),
            stack: vec![],
            errors: vec![],
        }
    }

    fn err(&mut self, e: String) {
        if !self.errors.contains(&e) {
            self.errors.push(e);
        }
    }

    /// The largest encoded size in bytes of the message, without a length prefix.
    pub fn message(&mut self, full: &str) -> u64 {
        if let Some(&s) = self.cache.get(full) {
            return s;
        }
        let Some(&m) = self.msgs.get(full) else {
            self.err(format!("{full}: unknown message type"));
            return 0;
        };
        if self.stack.iter().any(|s| s == full) {
            let at = self.stack.iter().position(|s| s == full).unwrap_or(0);
            let next = self.stack.get(at + 1).map_or(full, String::as_str);
            let f = m.fields.iter().find(|f| f.type_name == next);
            let via = f.map_or(String::new(), |f| format!(" through field {}", f.name));
            self.err(format!("{}: {full}: message contains itself{via}; a bound cannot be computed", m.file));
            return 0;
        }
        self.stack.push(full.to_string());
        let (mut sum, mut oneofs) = (0u64, HashMap::<u64, u64>::new());
        for f in &m.fields {
            let s = self.field(m, f);
            match f.oneof {
                Some(o) => {
                    let e = oneofs.entry(o).or_default();
                    *e = (*e).max(s);
                }
                None => sum += s,
            }
        }
        self.stack.pop();
        let size = sum + oneofs.values().sum::<u64>();
        self.cache.insert(full.to_string(), size);
        size
    }

    fn field(&mut self, m: &Message, f: &Field) -> u64 {
        let tag = varint_len(u64::from(f.number) << 3);
        let ctx = format!("{}: {}.{}", m.file, m.full_name, f.name);
        let b = &f.bounds;
        match f.card {
            "repeated" => {
                let Some(n) = b.items else {
                    self.err(format!("{ctx}: repeated has no bound; add (buf.validate.field).repeated.max_items"));
                    return 0;
                };
                let each = b.each.as_deref().cloned().unwrap_or_default();
                let e = self.value(f, &f.ty.clone(), &f.type_name.clone(), &each, &ctx, "repeated.items.");
                if f.expanded || matches!(f.ty.as_str(), "string" | "bytes" | "message") {
                    n * (tag + e)
                } else {
                    tag + varint_len(n * e) + n * e
                }
            }
            "map" => {
                let Some(n) = b.items else {
                    self.err(format!("{ctx}: map has no bound; add (buf.validate.field).map.max_pairs"));
                    return 0;
                };
                let (keys, vals) = (b.keys.as_deref().cloned().unwrap_or_default(), b.values.as_deref().cloned().unwrap_or_default());
                let k = self.value(f, &f.map_key.clone(), "", &keys, &ctx, "map.keys.");
                let v = self.value(f, &f.ty.clone(), &f.type_name.clone(), &vals, &ctx, "map.values.");
                let entry = 2 + k + v;
                n * (tag + varint_len(entry) + entry)
            }
            _ => tag + self.value(f, &f.ty.clone(), &f.type_name.clone(), b, &ctx, ""),
        }
    }

    fn value(&mut self, f: &Field, ty: &str, tname: &str, b: &Bounds, ctx: &str, path: &str) -> u64 {
        if let Some(s) = scalar(ty, b) {
            return s;
        }
        match ty {
            "string" | "bytes" => match byte_bound(ty, b) {
                Some(n) => varint_len(n) + n,
                None => {
                    self.err(format!("{ctx}: {ty} has no bound; add (buf.validate.field).{path}{ty}.max_len"));
                    0
                }
            },
            "enum" => match self.enums.get(tname) {
                Some(e) if e.values.first().is_some_and(|v| *v < 0) => 10,
                Some(e) => varint_len(e.values.last().copied().unwrap_or(0) as u64),
                None => {
                    self.err(format!("{ctx}: unknown enum type {tname}"));
                    0
                }
            },
            _ => {
                let s = self.message(tname);
                if f.delimited { s + varint_len(u64::from(f.number) << 3) } else { varint_len(s) + s }
            }
        }
    }

    /// True when the message has no fields, so its size cannot vary.
    pub fn fixed(&self, full: &str) -> bool {
        self.msgs.get(full).is_some_and(|m| m.fields.is_empty())
    }
}

/// A message that is too large: full name, largest size, and the methods that use it.
pub type Big = (String, u64, Vec<String>);

/// Records that a method uses a message that is too large; each message is kept once, with its methods.
pub fn note_big(big: &mut Vec<Big>, message: &str, size: u64, method: &str) {
    match big.iter_mut().find(|b| b.0 == message) {
        Some(b) if b.2.iter().any(|m| m == method) => {}
        Some(b) => b.2.push(method.into()),
        None => big.push((message.into(), size, vec![method.into()])),
    }
}

/// One error per message that is too large, naming its methods.
pub fn big_errors(big: &[Big], max: u64) -> Vec<String> {
    big.iter().map(|(n, s, u)| format!("{n}: needs at most {s} bytes, max_message is {max}; used by {}", u.join(", "))).collect()
}
