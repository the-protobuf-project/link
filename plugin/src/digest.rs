//! The digests of generator.md section 5: entry hash, prefix digest, schema digest.

use crate::sha256::sha256;

/// A digest: the first 4 bytes of a SHA-256, in byte order.
pub type Digest = [u8; 4];

fn first4(data: &[u8]) -> Digest {
    let h = sha256(data);
    [h[0], h[1], h[2], h[3]]
}

/// The creation text of an entry: id|kind|name|input|output with the byte 0x7C.
pub fn creation_text(id: u32, kind: &str, name: &str, input: &str, output: &str) -> String {
    format!("{id}|{kind}|{name}|{input}|{output}")
}

/// The entry hash of a creation text (5.1).
pub fn entry_hash(text: &str) -> Digest {
    first4(text.as_bytes())
}

/// The prefix digest d(k) from d(k-1) and the hash of entry k (5.2).
pub fn prefix(prev: Digest, hash: Digest) -> Digest {
    let mut b = [0u8; 8];
    b[..4].copy_from_slice(&prev);
    b[4..].copy_from_slice(&hash);
    first4(&b)
}

/// The digest of the canonical schema text (5.4).
pub fn schema(text: &str) -> Digest {
    first4(text.as_bytes())
}

/// The digest as the u32 read from its 4 bytes little-endian.
pub fn as_u32(d: Digest) -> u32 {
    u32::from_le_bytes(d)
}

/// The digest as 8 lowercase hex digits in byte order.
pub fn hex(d: Digest) -> String {
    d.iter().map(|b| format!("{b:02x}")).collect()
}

/// Reads 8 hex digits into a digest.
pub fn from_hex(s: &str) -> Option<Digest> {
    if s.len() != 8 || !s.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) {
        return None;
    }
    let v = u32::from_str_radix(s, 16).ok()?;
    Some(v.to_be_bytes())
}
