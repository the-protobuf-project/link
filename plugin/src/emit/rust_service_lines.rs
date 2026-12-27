//! The line breaks of rustfmt for the few shapes that the Rust generator writes (generator.md 12.16): a function header, a bound of
//! a where clause and a call. rustfmt accepts the text unchanged, which tests/rust_table.rs checks.

/// A function header up to and including its opening brace, as rustfmt writes it: on one line when it fits in 100 characters,
/// else with one parameter on each line; a where clause after it, each bound on its own line.
pub fn sig(indent: &str, head: &str, params: &[&str], ret: &str, wheres: &[String]) -> String {
    let ret = if ret.is_empty() { String::new() } else { format!(" -> {ret}") };
    let one = format!("{indent}{head}({}){ret}", params.join(", "));
    let mut o = if one.len() + if wheres.is_empty() { 2 } else { 0 } <= 100 {
        one
    } else {
        let ps: String = params.iter().map(|p| format!("{indent}    {p},\n")).collect();
        format!("{indent}{head}(\n{ps}{indent}){ret}")
    };
    if wheres.is_empty() {
        return o + " {\n";
    }
    o.push_str(&format!("\n{indent}where\n"));
    o.extend(wheres.iter().map(|w| bound(&format!("{indent}    "), w)));
    o + indent + "{\n"
}

/// The parts of a bound at its top-level plus signs: `F: Fn(A) -> Fut + Send` is `F: Fn(A) -> Fut` and `Send`.
fn split_plus(b: &str) -> Vec<String> {
    let (mut parts, mut depth, mut cur) = (vec![], 0i32, String::new());
    let chars: Vec<char> = b.chars().collect();
    for (i, &c) in chars.iter().enumerate() {
        match c {
            '<' | '(' => depth += 1,
            '>' if i > 0 && chars[i - 1] == '-' => {}
            '>' | ')' => depth -= 1,
            _ => {}
        }
        if c == '+' && depth == 0 && i > 0 && chars[i - 1] == ' ' {
            parts.push(cur.trim().to_string());
            cur.clear();
        } else {
            cur.push(c);
        }
    }
    parts.push(cur.trim().to_string());
    parts
}

/// One bound of a where clause with its comma: on one line when it fits in 100 characters, else broken before each plus sign.
pub fn bound(indent: &str, b: &str) -> String {
    if indent.len() + b.len() < 100 {
        return format!("{indent}{b},\n");
    }
    let parts = split_plus(b);
    let tail: String = parts[1..].iter().map(|p| format!("{indent}    + {p}\n")).collect();
    format!("{indent}{}\n{}", parts[0], tail).trim_end().to_string() + ",\n"
}

/// A call as rustfmt writes it: on one line when its arguments are at most 60 characters and the line at most 100, else one argument
/// on each line. The suffix (`.await`) follows the closing parenthesis, on the same line, or on the next one when the call is broken.
pub fn call(indent: &str, name: &str, args: &[&str], suffix: &str) -> String {
    let one = format!("{indent}{name}({}){suffix}", args.join(", "));
    if args.join(", ").len() <= 60 && one.len() <= 100 {
        return one + "\n";
    }
    let a: String = args.iter().map(|x| format!("{indent}    {x},\n")).collect();
    let tail = if suffix.is_empty() { String::new() } else { format!("{indent}{suffix}\n") };
    format!("{indent}{name}(\n{a}{indent})\n{tail}")
}
