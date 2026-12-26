//! The protobuf wire format: a strict reader for descriptors and a few writer helpers for the response.
//!
//! The reader rejects what it cannot read: a truncated varint or fixed value, a varint longer than 10 bytes or wider
//! than 64 bits, a length that runs past the end of its input, a field number outside 1..=536870911, a wire type that does
//! not exist, an unbalanced or too deeply nested group, a string that is not UTF-8, and a value of the wrong wire type.
//! Well formed groups are skipped as unknown fields, as protoc does. Iterating a [`Reader`] ends at the first fault
//! and records it; the caller reads it with [`take_error`] once it has consumed everything it wanted.

mod put;

pub use put::{put_bytes, put_uint, put_varint, varint_len};

use std::cell::RefCell;

/// The largest field number protobuf allows.
pub const MAX_FIELD: u64 = 536_870_911;
/// The deepest nesting of unknown groups the reader accepts.
pub const MAX_GROUP_DEPTH: usize = 64;

thread_local! {
    static FAULT: RefCell<Option<String>> = const { RefCell::new(None) };
}

fn fault(why: String) {
    FAULT.with(|f| {
        f.borrow_mut().get_or_insert(why);
    });
}

/// Forgets a recorded fault of this thread; call it before reading a new input.
pub fn clear_error() {
    FAULT.with(|f| *f.borrow_mut() = None);
}

/// Returns and clears the first fault the readers of this thread recorded, if any.
pub fn take_error() -> Option<String> {
    FAULT.with(|f| f.borrow_mut().take())
}

/// One decoded value of a field.
#[derive(Clone, Copy, Debug)]
pub enum Val<'a> {
    /// A varint (wire type 0).
    Varint(u64),
    /// A length-delimited value (wire type 2).
    Bytes(&'a [u8]),
    /// A fixed 32 or 64 bit value (wire types 1 and 5), zero extended.
    Fixed(u64),
}

impl<'a> Val<'a> {
    /// The integer of a varint or fixed value; a length-delimited value records a fault and gives 0.
    pub fn u(&self) -> u64 {
        match *self {
            Val::Varint(v) | Val::Fixed(v) => v,
            Val::Bytes(_) => {
                fault("a number was expected, a length-delimited value was found".into());
                0
            }
        }
    }
    /// The bytes of a length-delimited value; another wire type records a fault and gives an empty slice.
    pub fn b(&self) -> &'a [u8] {
        match *self {
            Val::Bytes(b) => b,
            _ => {
                fault("a length-delimited value was expected, a number was found".into());
                &[]
            }
        }
    }
    /// The bytes read as a string; invalid UTF-8 records a fault (the text is then lossy).
    pub fn s(&self) -> String {
        let b = self.b();
        std::str::from_utf8(b).map_or_else(
            |_| {
                fault("a string is not valid UTF-8".into());
                String::from_utf8_lossy(b).into_owned()
            },
            str::to_string,
        )
    }
}

/// Iterates the (field number, value) pairs of one message; a fault ends the iteration and is recorded.
pub struct Reader<'a> {
    buf: &'a [u8],
    pos: usize,
}

/// Starts reading the fields of the message in buf.
pub fn fields(buf: &[u8]) -> Reader<'_> {
    Reader { buf, pos: 0 }
}

/// Decodes a packed run of varints; a truncated or overlong one records a fault and ends the list.
pub fn packed_varints(b: &[u8]) -> Vec<u64> {
    let mut r = Reader { buf: b, pos: 0 };
    let mut out = vec![];
    while r.pos < b.len() {
        match r.varint() {
            Some(v) => out.push(v),
            None => break,
        }
    }
    out
}

impl<'a> Reader<'a> {
    fn bad<T>(&self, why: &str) -> Option<T> {
        fault(format!("{why} (at byte {})", self.pos));
        None
    }
    fn varint(&mut self) -> Option<u64> {
        let mut v = 0u64;
        for i in 0..10 {
            let Some(&b) = self.buf.get(self.pos) else { return self.bad("truncated varint") };
            self.pos += 1;
            if i == 9 && b > 1 {
                return self.bad(if b & 0x80 != 0 { "varint longer than 10 bytes" } else { "varint wider than 64 bits" });
            }
            v |= u64::from(b & 0x7f) << (7 * i);
            if b & 0x80 == 0 {
                return Some(v);
            }
        }
        None
    }
    fn take(&mut self, n: u64) -> Option<&'a [u8]> {
        let left = (self.buf.len() - self.pos) as u64;
        if n > left {
            return self.bad(&format!("a length of {n} bytes runs past the end of the input ({left} left)"));
        }
        let buf = self.buf;
        let s = &buf[self.pos..self.pos + n as usize];
        self.pos += n as usize;
        Some(s)
    }
    fn tag(&mut self) -> Option<(u64, u64)> {
        let t = self.varint()?;
        match t >> 3 {
            0 => self.bad("field number 0"),
            n if n > MAX_FIELD => self.bad(&format!("field number {n} is too large")),
            n => Some((n, t & 7)),
        }
    }
    /// The value of a non-group wire type; None after a fault.
    fn value(&mut self, wire: u64) -> Option<Val<'a>> {
        Some(match wire {
            0 => Val::Varint(self.varint()?),
            1 => Val::Fixed(u64::from_le_bytes(self.take(8)?.try_into().ok()?)),
            2 => {
                let len = self.varint()?;
                Val::Bytes(self.take(len)?)
            }
            5 => Val::Fixed(u64::from(u32::from_le_bytes(self.take(4)?.try_into().ok()?))),
            w => return self.bad(&format!("wire type {w} does not exist")),
        })
    }
    /// Skips the rest of a group whose start tag was just read.
    fn skip_group(&mut self, first: u64) -> Option<()> {
        let mut open = vec![first];
        while let Some(&cur) = open.last() {
            if self.pos >= self.buf.len() {
                return self.bad(&format!("group {cur} is not closed"));
            }
            match self.tag()? {
                (n, 3) if open.len() >= MAX_GROUP_DEPTH => return self.bad(&format!("group {n} nests deeper than {MAX_GROUP_DEPTH}")),
                (n, 3) => open.push(n),
                (n, 4) if n == cur => drop(open.pop()),
                (n, 4) => return self.bad(&format!("end of group {n} inside group {cur}")),
                (_, w) => drop(self.value(w)?),
            }
        }
        Some(())
    }
}

impl<'a> Iterator for Reader<'a> {
    type Item = (u32, Val<'a>);
    fn next(&mut self) -> Option<Self::Item> {
        loop {
            if self.pos >= self.buf.len() {
                return None;
            }
            let (n, wire) = self.tag()?;
            match wire {
                3 => self.skip_group(n)?,
                4 => return self.bad(&format!("end of group {n} without a start")),
                w => {
                    let v = self.value(w)?;
                    return Some((n as u32, v));
                }
            }
        }
    }
}
