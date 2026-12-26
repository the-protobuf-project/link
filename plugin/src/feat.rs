//! Edition features, resolved the way a file, a message and a field inherit them.

use crate::wire::fields;

/// The features that change what a field looks like on the wire.
#[derive(Clone, Copy, Debug)]
pub struct Feat {
    /// Field presence: 1 explicit, 2 implicit, 3 legacy required.
    pub presence: u64,
    /// True when enums are open.
    pub enum_open: bool,
    /// True when repeated scalars are packed.
    pub packed: bool,
    /// True when message fields are delimited (group encoding).
    pub delimited: bool,
}

impl Feat {
    /// The defaults of a syntax ("proto2", "proto3") or of an edition (1000 is 2023, 1001 is 2024).
    pub fn defaults(syntax: &str, edition: u64) -> Feat {
        let proto2 = ((syntax == "proto2" || syntax.is_empty()) && edition == 0) || edition == 998;
        let proto3 = syntax == "proto3" || edition == 999;
        Feat { presence: if proto3 { 2 } else { 1 }, enum_open: !proto2, packed: !proto2, delimited: false }
    }

    /// Applies a FeatureSet message on top of this one.
    pub fn apply(mut self, set: &[u8]) -> Feat {
        for (n, v) in fields(set) {
            match (n, v.u()) {
                (1, x) => self.presence = x,
                (2, x) => self.enum_open = x == 1,
                (3, x) => self.packed = x == 1,
                (5, x) => self.delimited = x == 2,
                _ => {}
            }
        }
        self
    }

    /// Applies the features found in an options message whose features field has the given number.
    pub fn from_options(self, options: &[u8], field: u32) -> Feat {
        fields(options).filter(|(n, _)| *n == field).fold(self, |f, (_, v)| f.apply(v.b()))
    }
}
