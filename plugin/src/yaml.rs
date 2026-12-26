//! A small YAML reader for link.yaml and link.lock: block maps and lists, flow maps and lists, scalars, comments.

/// A value with the line it starts on (1-based).
#[derive(Clone, Debug, PartialEq)]
pub struct Node {
    /// Line number.
    pub line: usize,
    /// The value.
    pub v: V,
}

/// The three shapes: a scalar, a map in file order, a list.
#[derive(Clone, Debug, PartialEq)]
pub enum V {
    /// A scalar, unquoted.
    Str(String),
    /// A map; keys keep their line in the node of the value.
    Map(Vec<(String, Node)>),
    /// A list.
    List(Vec<Node>),
}

impl Node {
    /// The scalar text, if this is a scalar.
    pub fn str(&self) -> Option<&str> {
        if let V::Str(s) = &self.v { Some(s) } else { None }
    }
    /// The value of a key of a map.
    pub fn get(&self, k: &str) -> Option<&Node> {
        if let V::Map(m) = &self.v { m.iter().find(|(x, _)| x == k).map(|(_, n)| n) } else { None }
    }
}

type Line = (usize, String, usize);

fn strip(s: &str) -> String {
    let (mut q, mut prev) = (None, ' ');
    for (i, c) in s.char_indices() {
        match q {
            Some(x) if c == x => q = None,
            Some(_) => {}
            None if c == '"' || c == '\'' => q = Some(c),
            None if c == '#' && prev == ' ' => return s[..i].trim_end().to_string(),
            None => {}
        }
        prev = c;
    }
    s.trim_end().to_string()
}

fn unquote(s: &str) -> String {
    let s = s.trim();
    let b = s.as_bytes();
    if b.len() >= 2 && (b[0] == b'"' || b[0] == b'\'') && b[b.len() - 1] == b[0] { s[1..s.len() - 1].to_string() } else { s.to_string() }
}

fn split_key(t: &str) -> Option<(&str, &str)> {
    let i = t.find(": ").or_else(|| t.ends_with(':').then(|| t.len() - 1))?;
    Some((t[..i].trim(), t[i + 1..].trim()))
}

fn flow(s: &str, line: usize) -> Result<(Node, &str), String> {
    let s = s.trim_start();
    let close = if s.starts_with('{') { '}' } else { ']' };
    let (mut rest, mut map, mut list) = (&s[1..], vec![], vec![]);
    loop {
        rest = rest.trim_start();
        if let Some(r) = rest.strip_prefix(close) {
            let v = if close == '}' { V::Map(map) } else { V::List(list) };
            return Ok((Node { line, v }, r));
        }
        let key = if close == '}' {
            let i = rest.find(':').ok_or(format!("line {line}: expected key: value"))?;
            let k = unquote(&rest[..i]);
            rest = rest[i + 1..].trim_start();
            Some(k)
        } else {
            None
        };
        let (node, r) = if rest.starts_with('{') || rest.starts_with('[') {
            flow(rest, line)?
        } else {
            let i = rest.find([',', '}', ']']).ok_or(format!("line {line}: unterminated flow"))?;
            (Node { line, v: V::Str(unquote(&rest[..i])) }, &rest[i..])
        };
        match key {
            Some(k) => map.push((k, node)),
            None => list.push(node),
        }
        rest = r.trim_start().strip_prefix(',').unwrap_or(r);
    }
}

fn value(t: &str, lines: &mut [Line], i: &mut usize, indent: usize, line: usize) -> Result<Node, String> {
    if t.starts_with('{') || t.starts_with('[') {
        return Ok(flow(t, line)?.0);
    }
    if !t.is_empty() {
        return Ok(Node { line, v: V::Str(unquote(t)) });
    }
    match lines.get(*i) {
        Some(l) if l.0 > indent || (l.0 == indent && l.1.starts_with("- ")) => block(lines, i, l.0),
        _ => Ok(Node { line, v: V::Str(String::new()) }),
    }
}

fn block(lines: &mut [Line], i: &mut usize, indent: usize) -> Result<Node, String> {
    let line = lines[*i].2;
    let is_list = lines[*i].1.starts_with("- ") || lines[*i].1 == "-";
    let (mut map, mut list) = (vec![], vec![]);
    while *i < lines.len() && lines[*i].0 == indent {
        let (_, text, ln) = lines[*i].clone();
        if is_list {
            let rest = text.strip_prefix('-').unwrap_or("").trim_start().to_string();
            let off = text.len() - rest.len();
            lines[*i] = (indent + off, rest.clone(), ln);
            if split_key(&rest).is_some() && !rest.starts_with(['{', '[', '"', '\'']) {
                list.push(block(lines, i, indent + off)?);
            } else {
                *i += 1;
                list.push(value(&rest, lines, i, indent, ln)?);
            }
        } else {
            let (k, v) = split_key(&text).ok_or(format!("line {ln}: expected \"key: value\""))?;
            *i += 1;
            let node = value(v, lines, i, indent, ln)?;
            if map.iter().any(|(x, _): &(String, Node)| x == k) {
                return Err(format!("line {ln}: duplicate key \"{k}\""));
            }
            map.push((k.to_string(), node));
        }
    }
    Ok(Node { line, v: if is_list { V::List(list) } else { V::Map(map) } })
}

/// Parses a document; an empty document is an empty map. Errors read "line N: ...".
pub fn parse(text: &str) -> Result<Node, String> {
    let mut lines: Vec<Line> = text
        .lines()
        .enumerate()
        .map(|(n, l)| (l.len() - l.trim_start().len(), strip(l.trim_start()), n + 1))
        .filter(|l| !l.1.is_empty())
        .collect();
    if lines.is_empty() {
        return Ok(Node { line: 1, v: V::Map(vec![]) });
    }
    let indent = lines[0].0;
    let mut i = 0;
    let n = block(&mut lines, &mut i, indent)?;
    if i < lines.len() {
        return Err(format!("line {}: unexpected indentation", lines[i].2));
    }
    Ok(n)
}
