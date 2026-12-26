//! Glob matching of full names: * within a name segment, ** across dots, ? one character.

/// True when text matches the pattern.
pub fn matches(pat: &str, text: &str) -> bool {
    go(pat.as_bytes(), text.as_bytes())
}

fn go(p: &[u8], t: &[u8]) -> bool {
    match p.first() {
        None => t.is_empty(),
        Some(b'*') if p.get(1) == Some(&b'*') => {
            let rest = &p[2..];
            (0..=t.len()).any(|i| go(rest, &t[i..]))
        }
        Some(b'*') => {
            let rest = &p[1..];
            (0..=t.len()).take_while(|&i| i == 0 || t[i - 1] != b'.').any(|i| go(rest, &t[i..]))
        }
        Some(b'?') => !t.is_empty() && go(&p[1..], &t[1..]),
        Some(c) => t.first() == Some(c) && go(&p[1..], &t[1..]),
    }
}
