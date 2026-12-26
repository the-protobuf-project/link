//! The bounds of a field, read from its buf.validate rules (extension 1159 of FieldOptions).

use crate::wire::{Val, fields};

/// What the rules of one field say about its size. A missing member means no bound.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Bounds {
    /// Largest number of characters of a string (max_len or len); a character is at most 4 bytes.
    pub length: Option<u64>,
    /// Largest number of bytes of a string or bytes value.
    pub bytes: Option<u64>,
    /// Largest number of items of a repeated field or pairs of a map.
    pub items: Option<u64>,
    /// Smallest value of a number (inclusive).
    pub lo: Option<i128>,
    /// Largest value of a number (inclusive).
    pub hi: Option<i128>,
    /// The bounds of each element of a repeated field.
    pub each: Option<Box<Bounds>>,
    /// The bounds of the keys of a map.
    pub keys: Option<Box<Bounds>>,
    /// The bounds of the values of a map.
    pub values: Option<Box<Bounds>>,
}

fn unzig(v: u64) -> i128 {
    i128::from(v >> 1) ^ -i128::from(v & 1)
}

fn number(ty: u32, v: Val) -> i128 {
    match ty {
        3 | 4 => i128::from(v.u() as i64),
        7 | 8 => unzig(v.u()),
        _ => i128::from(v.u()),
    }
}

/// Reads one buf.validate.FieldRules message.
pub fn parse_rules(b: &[u8]) -> Bounds {
    let mut r = Bounds::default();
    for (ty, v) in fields(b) {
        match ty {
            3..=8 => {
                for (n, x) in fields(v.b()).filter(|(n, _)| (2..=5).contains(n)) {
                    let x = number(ty, x);
                    match n {
                        2 => r.hi = r.hi.min(Some(x - 1)).or(Some(x - 1)),
                        3 => r.hi = r.hi.min(Some(x)).or(Some(x)),
                        4 => r.lo = r.lo.max(Some(x + 1)).or(Some(x + 1)),
                        _ => r.lo = r.lo.max(Some(x)).or(Some(x)),
                    }
                }
            }
            14 | 15 => {
                for (n, x) in fields(v.b()) {
                    let m = |cur: Option<u64>| Some(cur.map_or(x.u(), |c| c.min(x.u())));
                    match (ty, n) {
                        (14, 3 | 19) => r.length = m(r.length),
                        (14, 5 | 20) | (15, 3 | 13) => r.bytes = m(r.bytes),
                        _ => {}
                    }
                }
            }
            18 | 19 => {
                for (n, x) in fields(v.b()) {
                    match (ty, n) {
                        (18, 2) | (19, 2) => r.items = Some(x.u()),
                        (18, 4) => r.each = Some(Box::new(parse_rules(x.b()))),
                        (19, 4) => r.keys = Some(Box::new(parse_rules(x.b()))),
                        (19, 5) => r.values = Some(Box::new(parse_rules(x.b()))),
                        _ => {}
                    }
                }
            }
            _ => {}
        }
    }
    r
}
