//! Go names: the keywords, the exported spelling of a proto name, and the parts of a go_package value.

/// True for a keyword of Go: it cannot be a package name or an import alias.
pub fn is_go_keyword(s: &str) -> bool {
    const WORDS: &str = "break case chan const continue default defer else fallthrough for func go goto if import interface map package range return select struct switch type var";
    WORDS.split(' ').any(|k| k == s)
}

/// The exported spelling of a proto name, as protoc-gen-go writes it: the first letter in upper case, an underscore before a
/// lower case letter dropped and the letter in upper case (get_foo is GetFoo), a leading underscore an X.
pub fn go_camel(s: &str) -> String {
    let mut out = String::new();
    let c: Vec<char> = s.chars().collect();
    let mut up = true;
    for (i, &ch) in c.iter().enumerate() {
        if ch == '_' && c.get(i + 1).is_some_and(|n| n.is_ascii_lowercase()) && i > 0 {
            up = true;
        } else if ch == '_' && i == 0 {
            out.push('X');
            up = false;
        } else if up {
            out.extend(ch.to_uppercase());
            up = false;
        } else {
            out.push(ch);
        }
    }
    out
}

/// The Go type name of a message below its package: Outer.Inner is Outer_Inner.
pub fn go_type_name(rest: &str) -> String {
    rest.split('.').map(go_camel).collect::<Vec<_>>().join("_")
}

/// True for an exported Go identifier: an ASCII capital, then letters, digits and underscores.
pub fn is_exported(s: &str) -> bool {
    s.starts_with(|c: char| c.is_ascii_uppercase()) && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
}

/// A package name made of text: lower case letters, digits and underscores; a leading digit gets a p before it.
pub fn sanitize(s: &str) -> String {
    let t: String = s.chars().map(|c| if c.is_ascii_alphanumeric() || c == '_' { c.to_ascii_lowercase() } else { '_' }).collect();
    if t.starts_with(|c: char| c.is_ascii_digit()) { format!("p{t}") } else { t }
}

/// A go_package value: the import path and the explicit package name after a semicolon, if any.
pub fn split(spec: &str) -> (&str, Option<&str>) {
    match spec.split_once(';') {
        Some((p, n)) => (p, Some(n)),
        None => (spec, None),
    }
}

/// The package name of a go_package value: the name after the semicolon, else the last element of the path.
pub fn package_name(spec: &str) -> String {
    let (path, name) = split(spec);
    name.map_or_else(|| sanitize(path.rsplit('/').next().unwrap_or(path)), str::to_string)
}

/// The name an import of the path gets in a file: the package name, and a version element (v1) joined to the element before it.
pub fn alias(spec: &str) -> String {
    let (path, name) = split(spec);
    if let Some(n) = name {
        return n.to_string();
    }
    let parts: Vec<&str> = path.split('/').collect();
    let last = parts.last().copied().unwrap_or("");
    let version = last.len() > 1 && last.starts_with('v') && last[1..].chars().all(|c| c.is_ascii_digit());
    match (version, parts.len() > 1) {
        (true, true) => sanitize(&format!("{}{last}", parts[parts.len() - 2])),
        _ => sanitize(last),
    }
}
