//! Rust names of a run (generator.md 12.16): the spellings of prost-build (heck's snake and upper camel case, and its raw-identifier
//! rule), the shape of a module path, and the Rust path of a payload message. Nothing here runs unless the target rust is on.

/// True for a keyword that prost-build writes as a raw identifier: `type` is `r#type`.
fn is_raw_keyword(s: &str) -> bool {
    const WORDS: &str = "as break const continue else enum false fn for if impl in let loop match mod move mut pub ref return static struct trait true type unsafe use where while dyn abstract become box do final macro override priv typeof unsized virtual yield async await try gen";
    WORDS.split(' ').any(|k| k == s)
}

/// True for a keyword of Rust that cannot be a raw identifier: prost-build adds an underscore to it.
fn is_plain_keyword(s: &str) -> bool {
    matches!(s, "_" | "super" | "self" | "Self" | "extern" | "crate")
}

/// prost-build's sanitize_identifier: a raw identifier for a keyword, an underscore added when it cannot be raw, an underscore in
/// front of a leading digit.
pub fn sanitize(s: &str) -> String {
    if is_raw_keyword(s) {
        format!("r#{s}")
    } else if is_plain_keyword(s) {
        format!("{s}_")
    } else if s.starts_with(|c: char| c.is_numeric()) {
        format!("_{s}")
    } else {
        s.to_string()
    }
}

/// The words of a name, as heck splits them: at every character that is not a letter or a digit, after a lower case letter that is
/// followed by an upper case one, and before the last capital of a run of capitals that is followed by a lower case letter.
pub fn words(s: &str) -> Vec<String> {
    let mut out = vec![];
    for word in s.split(|c: char| !c.is_alphanumeric()) {
        let chars: Vec<char> = word.chars().collect();
        let (mut init, mut lower, mut upper) = (0, false, false);
        for (i, &c) in chars.iter().enumerate() {
            let Some(&next) = chars.get(i + 1) else {
                out.push(chars[init..].iter().collect::<String>());
                break;
            };
            let (now_lower, now_upper) = if c.is_lowercase() {
                (true, false)
            } else if c.is_uppercase() {
                (false, true)
            } else {
                (lower, upper)
            };
            if now_lower && next.is_uppercase() {
                out.push(chars[init..=i].iter().collect());
                (init, lower, upper) = (i + 1, false, false);
            } else if upper && c.is_uppercase() && next.is_lowercase() {
                out.push(chars[init..i].iter().collect());
                (init, lower, upper) = (i, false, false);
            } else {
                (lower, upper) = (now_lower, now_upper);
            }
        }
    }
    out.retain(|w| !w.is_empty());
    out
}

/// heck's snake case: PublishReading is publish_reading, HTTPGet is http_get.
pub fn snake(s: &str) -> String {
    words(s).iter().map(|w| w.to_lowercase()).collect::<Vec<_>>().join("_")
}

/// heck's upper camel case: publish_reading is PublishReading, HTTPGet is HttpGet.
pub fn upper_camel(s: &str) -> String {
    words(s)
        .iter()
        .map(|w| {
            let mut c = w.chars();
            c.next().map(|f| f.to_uppercase().chain(c.flat_map(char::to_lowercase)).collect::<String>()).unwrap_or_default()
        })
        .collect()
}

/// The name of a field, a member or a module as prost-build writes it.
pub fn field_name(s: &str) -> String {
    match snake(s) {
        t if t.is_empty() => t,
        t => sanitize(&t),
    }
}

/// The name of a type as prost-build writes it.
pub fn type_name(s: &str) -> String {
    match upper_camel(s) {
        t if t.is_empty() => t,
        t => sanitize(&t),
    }
}

/// The name of a constant: the upper case of the snake case.
pub fn constant(s: &str) -> String {
    snake(s).to_uppercase()
}

/// True for an identifier of a path: letters, digits and underscores, not starting with a digit, a raw identifier allowed.
fn is_segment(s: &str) -> bool {
    let s = s.strip_prefix("r#").unwrap_or(s);
    s.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_') && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
}

/// True for one element of a path: an identifier that is not a keyword, or a raw identifier.
fn is_element(p: &str) -> bool {
    match p.strip_prefix("r#") {
        Some(r) => is_segment(r),
        None => is_segment(p) && !is_raw_keyword(p) && !is_plain_keyword(p),
    }
}

/// True for a module path: identifiers separated by `::`, a leading `::`, or `crate`, or `self` and `super` as first elements. A
/// keyword is only accepted written raw.
pub fn is_module_path(s: &str) -> bool {
    let body = s.strip_prefix("::").unwrap_or(s);
    let parts: Vec<&str> = body.split("::").collect();
    let skip = match (s.starts_with("::"), parts[0]) {
        (true, _) => 0,
        (false, "crate") => 1,
        _ => parts.iter().take_while(|p| matches!(**p, "self" | "super")).count(),
    };
    !body.is_empty() && parts[skip..].iter().all(|p| is_element(p))
}

/// True for an upper camel case type name that a service may have: a capital, then letters and digits, and not Self.
pub fn is_type_name(s: &str) -> bool {
    s.starts_with(|c: char| c.is_ascii_uppercase()) && s.chars().all(|c| c.is_ascii_alphanumeric()) && s != "Self"
}

/// The Rust path of a message of google.protobuf as prost-build writes it by default, and None for a message that is not one of the
/// well-known types it knows.
pub fn well_known(name: &str) -> Option<String> {
    Some(match name {
        "Empty" => "()".into(),
        "BoolValue" => "bool".into(),
        "BytesValue" => "Vec<u8>".into(),
        "DoubleValue" => "f64".into(),
        "FloatValue" => "f32".into(),
        "Int32Value" => "i32".into(),
        "Int64Value" => "i64".into(),
        "StringValue" => "String".into(),
        "UInt32Value" => "u32".into(),
        "UInt64Value" => "u64".into(),
        n => format!("::prost_types::{}", type_name(n)),
    })
}
