//! Names: snake case, upper case and the C and C++ spelling of proto names.

/// snake_case of a CamelCase name: SetInterval is set_interval, GetHTTPUrl is get_http_url.
pub fn snake(s: &str) -> String {
    let c: Vec<char> = s.chars().collect();
    let mut out = String::new();
    for (i, &ch) in c.iter().enumerate() {
        if ch.is_uppercase() && i > 0 {
            let prev = c[i - 1];
            let next_lower = c.get(i + 1).is_some_and(|n| n.is_lowercase());
            if prev.is_lowercase() || prev.is_ascii_digit() || (prev.is_uppercase() && next_lower) {
                out.push('_');
            }
        }
        out.extend(ch.to_lowercase());
    }
    out
}

/// A message name in a package: the part after the package.
pub fn rest<'a>(full: &'a str, package: &str) -> &'a str {
    full.strip_prefix(package).and_then(|r| r.strip_prefix('.')).unwrap_or(full)
}

/// The C type name of nanopb: dots become underscores (acme_thermo_v1_Reading).
pub fn c_type(full: &str) -> String {
    full.replace('.', "_")
}

/// The qualified C++ type name: ::acme::thermo::v1::Reading.
pub fn cpp_type(full: &str, package: &str) -> String {
    let pkg = if package.is_empty() { String::new() } else { format!("::{}", package.replace('.', "::")) };
    format!("{pkg}::{}", rest(full, package).replace('.', "::"))
}

/// The name of a message inside the generated names: the simple name, nested names joined (Foo.Bar is FooBar).
pub fn short(full: &str, package: &str) -> String {
    rest(full, package).replace('.', "")
}

/// True for a Kotlin or C style identifier: a letter or _, then letters, digits and _.
pub fn is_ident(s: &str) -> bool {
    s.chars().next().is_some_and(|c| c.is_ascii_alphabetic() || c == '_') && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
}

/// True when the name is a hard keyword of Kotlin: it cannot be a package segment or a name without backticks, which
/// ktlint and detekt refuse.
pub fn is_kt_keyword(s: &str) -> bool {
    const HARD: &str = "as break class continue do else false for fun if in interface is null object package return super this throw true try typealias typeof val var when while";
    HARD.split(' ').any(|k| k == s)
}

/// True when the name is a keyword of Swift that cannot be a member name without backticks (or that would be confusing with them).
pub fn is_swift_keyword(s: &str) -> bool {
    const WORDS: &str = "Any Protocol Self Type as associatedtype break case catch class continue default defer deinit do else enum extension fallthrough false fileprivate for func guard if import in init inout internal is let nil open operator private precedencegroup public repeat rethrows return self static struct subscript super switch throw throws true try typealias var where while";
    WORDS.split(' ').any(|k| k == s)
}

/// The name of a method or message as a Kotlin member: the first letter in lower case (SetInterval is setInterval).
pub fn lower_camel(s: &str) -> String {
    let mut c = s.chars();
    c.next().map_or(String::new(), |f| f.to_lowercase().chain(c).collect())
}

/// A C identifier made of a prefix and a name, in upper case.
pub fn upper(s: &str) -> String {
    s.to_uppercase()
}
