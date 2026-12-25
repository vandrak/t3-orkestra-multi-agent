//! Level-0 deterministic gate: JSON validity, heuristic delimiter balance and
//! simple secret patterns. Pure `std`, no network, no clock, stable output.

use std::fs;
use std::path::{Path, PathBuf};

const SKIP_DIRS: &[&str] = &[".git", "target", "node_modules", "__pycache__", ".venv"];

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Finding {
    pub path: String,
    pub line: usize,
    pub col: usize,
    pub rule: &'static str,
    pub message: String,
}

impl Finding {
    fn new(path: &Path, line: usize, col: usize, rule: &'static str, message: impl Into<String>) -> Self {
        Finding {
            path: path.display().to_string(),
            line,
            col,
            rule,
            message: message.into(),
        }
    }

    pub fn render(&self) -> String {
        format!("FINDING {}:{}:{} [{}] {}", self.path, self.line, self.col, self.rule, self.message)
    }
}

pub struct Report {
    pub files: usize,
    pub findings: Vec<Finding>,
}

/// Scans a file or a directory tree (deterministic order, skipped dirs excluded).
pub fn scan_path(root: &Path) -> Result<Report, String> {
    let meta = fs::symlink_metadata(root).map_err(|e| format!("cannot read {}: {}", root.display(), e))?;
    let mut files = Vec::new();
    if meta.file_type().is_symlink() {
        return Err(format!("refusing symlink: {}", root.display()));
    } else if meta.is_dir() {
        collect_files(root, &mut files)?;
    } else {
        files.push(root.to_path_buf());
    }

    let mut findings = Vec::new();
    let mut scanned = 0usize;
    for file in &files {
        let bytes = fs::read(file).map_err(|e| format!("cannot read {}: {}", file.display(), e))?;
        if bytes.contains(&0) {
            continue; // binary file
        }
        let text = match String::from_utf8(bytes) {
            Ok(t) => t,
            Err(_) => {
                findings.push(Finding::new(file, 1, 1, "encoding", "file is not valid UTF-8"));
                continue;
            }
        };
        scanned += 1;
        scan_text(file, &text, &mut findings);
    }
    Ok(Report { files: scanned, findings })
}

fn collect_files(dir: &Path, out: &mut Vec<PathBuf>) -> Result<(), String> {
    let mut entries: Vec<PathBuf> = fs::read_dir(dir)
        .map_err(|e| format!("cannot read {}: {}", dir.display(), e))?
        .filter_map(|e| e.ok().map(|e| e.path()))
        .collect();
    entries.sort();
    for path in entries {
        let meta = match fs::symlink_metadata(&path) {
            Ok(m) => m,
            Err(_) => continue,
        };
        if meta.file_type().is_symlink() {
            continue;
        }
        if meta.is_dir() {
            let name = path.file_name().and_then(|n| n.to_str()).unwrap_or("");
            if SKIP_DIRS.contains(&name) {
                continue;
            }
            collect_files(&path, out)?;
        } else if meta.is_file() {
            out.push(path);
        }
    }
    Ok(())
}

fn scan_text(path: &Path, text: &str, findings: &mut Vec<Finding>) {
    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e.to_ascii_lowercase())
        .unwrap_or_default();
    if ext == "json" {
        if let Err(e) = validate_json(text) {
            findings.push(Finding::new(path, e.line, e.col, "json", e.message));
        }
    }
    if let Some(lang) = lang_for(&ext) {
        if let Some((line, col, message)) = check_delimiters(lang, text) {
            findings.push(Finding::new(path, line, col, "syntax", message));
        }
    }
    scan_secrets(path, text, findings);
}

// ---------------------------------------------------------------------------
// JSON (RFC 8259 subset check, strict)
// ---------------------------------------------------------------------------

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct JsonError {
    pub line: usize,
    pub col: usize,
    pub message: String,
}

pub fn validate_json(text: &str) -> Result<(), JsonError> {
    let body = text.strip_prefix('\u{feff}').unwrap_or(text);
    let mut p = JsonParser { b: body.as_bytes(), i: 0 };
    p.skip_ws();
    if p.i >= p.b.len() {
        return Err(p.err(p.i, "empty JSON document"));
    }
    p.value(0)?;
    p.skip_ws();
    if p.i < p.b.len() {
        return Err(p.err(p.i, "unexpected trailing content"));
    }
    Ok(())
}

struct JsonParser<'a> {
    b: &'a [u8],
    i: usize,
}

impl<'a> JsonParser<'a> {
    fn err(&self, at: usize, message: &str) -> JsonError {
        let mut line = 1usize;
        let mut col = 1usize;
        for &c in &self.b[..at.min(self.b.len())] {
            if c == b'\n' {
                line += 1;
                col = 1;
            } else {
                col += 1;
            }
        }
        JsonError { line, col, message: message.to_string() }
    }

    fn skip_ws(&mut self) {
        while self.i < self.b.len() && matches!(self.b[self.i], b' ' | b'\t' | b'\r' | b'\n') {
            self.i += 1;
        }
    }

    fn value(&mut self, depth: usize) -> Result<(), JsonError> {
        if depth > 128 {
            return Err(self.err(self.i, "nesting too deep"));
        }
        let c = match self.b.get(self.i) {
            Some(&c) => c,
            None => return Err(self.err(self.i, "unexpected end of input")),
        };
        match c {
            b'{' => self.object(depth),
            b'[' => self.array(depth),
            b'"' => self.string(),
            b't' => self.literal(b"true"),
            b'f' => self.literal(b"false"),
            b'n' => self.literal(b"null"),
            b'-' | b'0'..=b'9' => self.number(),
            _ => Err(self.err(self.i, "unexpected token")),
        }
    }

    fn literal(&mut self, word: &[u8]) -> Result<(), JsonError> {
        if self.b[self.i..].starts_with(word) {
            self.i += word.len();
            Ok(())
        } else {
            Err(self.err(self.i, "unexpected token"))
        }
    }

    fn object(&mut self, depth: usize) -> Result<(), JsonError> {
        self.i += 1; // {
        self.skip_ws();
        if self.b.get(self.i) == Some(&b'}') {
            self.i += 1;
            return Ok(());
        }
        loop {
            self.skip_ws();
            if self.b.get(self.i) != Some(&b'"') {
                return Err(self.err(self.i, "expected string key"));
            }
            self.string()?;
            self.skip_ws();
            if self.b.get(self.i) != Some(&b':') {
                return Err(self.err(self.i, "expected ':'"));
            }
            self.i += 1;
            self.skip_ws();
            self.value(depth + 1)?;
            self.skip_ws();
            match self.b.get(self.i) {
                Some(&b',') => {
                    self.i += 1;
                }
                Some(&b'}') => {
                    self.i += 1;
                    return Ok(());
                }
                _ => return Err(self.err(self.i, "expected ',' or '}'")),
            }
        }
    }

    fn array(&mut self, depth: usize) -> Result<(), JsonError> {
        self.i += 1; // [
        self.skip_ws();
        if self.b.get(self.i) == Some(&b']') {
            self.i += 1;
            return Ok(());
        }
        loop {
            self.skip_ws();
            self.value(depth + 1)?;
            self.skip_ws();
            match self.b.get(self.i) {
                Some(&b',') => {
                    self.i += 1;
                }
                Some(&b']') => {
                    self.i += 1;
                    return Ok(());
                }
                _ => return Err(self.err(self.i, "expected ',' or ']'")),
            }
        }
    }

    fn string(&mut self) -> Result<(), JsonError> {
        let start = self.i;
        self.i += 1; // opening quote
        while self.i < self.b.len() {
            let c = self.b[self.i];
            match c {
                b'"' => {
                    self.i += 1;
                    return Ok(());
                }
                b'\\' => {
                    self.i += 1;
                    let esc = match self.b.get(self.i) {
                        Some(&e) => e,
                        None => return Err(self.err(start, "unterminated string")),
                    };
                    match esc {
                        b'"' | b'\\' | b'/' | b'b' | b'f' | b'n' | b'r' | b't' => self.i += 1,
                        b'u' => {
                            if self.i + 4 >= self.b.len()
                                || !self.b[self.i + 1..self.i + 5].iter().all(|h| h.is_ascii_hexdigit())
                            {
                                return Err(self.err(self.i, "invalid unicode escape"));
                            }
                            self.i += 5;
                        }
                        _ => return Err(self.err(self.i, "invalid escape sequence")),
                    }
                }
                0x00..=0x1f => return Err(self.err(self.i, "control character in string")),
                _ => self.i += 1,
            }
        }
        Err(self.err(start, "unterminated string"))
    }

    fn number(&mut self) -> Result<(), JsonError> {
        let start = self.i;
        if self.b.get(self.i) == Some(&b'-') {
            self.i += 1;
        }
        match self.b.get(self.i) {
            Some(&b'0') => {
                self.i += 1;
                if matches!(self.b.get(self.i), Some(b'0'..=b'9')) {
                    return Err(self.err(self.i, "leading zero in number"));
                }
            }
            Some(b'1'..=b'9') => {
                self.i += 1;
                while matches!(self.b.get(self.i), Some(b'0'..=b'9')) {
                    self.i += 1;
                }
            }
            _ => return Err(self.err(start, "invalid number")),
        }
        if self.b.get(self.i) == Some(&b'.') {
            self.i += 1;
            if !matches!(self.b.get(self.i), Some(b'0'..=b'9')) {
                return Err(self.err(self.i, "invalid number fraction"));
            }
            while matches!(self.b.get(self.i), Some(b'0'..=b'9')) {
                self.i += 1;
            }
        }
        if matches!(self.b.get(self.i), Some(b'e') | Some(b'E')) {
            self.i += 1;
            if matches!(self.b.get(self.i), Some(b'+') | Some(b'-')) {
                self.i += 1;
            }
            if !matches!(self.b.get(self.i), Some(b'0'..=b'9')) {
                return Err(self.err(self.i, "invalid number exponent"));
            }
            while matches!(self.b.get(self.i), Some(b'0'..=b'9')) {
                self.i += 1;
            }
        }
        Ok(())
    }
}

// ---------------------------------------------------------------------------
// Heuristic delimiter balance
// ---------------------------------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Lang {
    Rust,
    PythonLike,
    Script,
}

fn lang_for(ext: &str) -> Option<Lang> {
    match ext {
        "rs" => Some(Lang::Rust),
        "py" | "toml" => Some(Lang::PythonLike),
        "js" | "jsx" | "mjs" | "cjs" | "ts" | "tsx" => Some(Lang::Script),
        _ => None,
    }
}

struct Cursor<'a> {
    b: &'a [u8],
    i: usize,
    line: usize,
    col: usize,
}

impl<'a> Cursor<'a> {
    fn peek(&self, k: usize) -> Option<u8> {
        self.b.get(self.i + k).copied()
    }

    fn bump(&mut self) -> Option<u8> {
        let c = self.peek(0)?;
        self.i += 1;
        if c == b'\n' {
            self.line += 1;
            self.col = 1;
        } else {
            self.col += 1;
        }
        Some(c)
    }

    fn skip_line(&mut self) {
        while let Some(c) = self.peek(0) {
            if c == b'\n' {
                break;
            }
            self.bump();
        }
    }

    fn skip_until(&mut self, end: &[u8], start_line: usize, start_col: usize, what: &str) -> Option<(usize, usize, String)> {
        while self.i < self.b.len() {
            if self.b[self.i..].starts_with(end) {
                for _ in 0..end.len() {
                    self.bump();
                }
                return None;
            }
            self.bump();
        }
        Some((start_line, start_col, format!("unterminated {}", what)))
    }
}

fn matching(open: u8) -> u8 {
    match open {
        b'(' => b')',
        b'[' => b']',
        b'{' => b'}',
        _ => 0,
    }
}

fn check_delimiters(lang: Lang, text: &str) -> Option<(usize, usize, String)> {
    let mut c = Cursor { b: text.as_bytes(), i: 0, line: 1, col: 1 };
    let mut stack: Vec<(u8, usize, usize)> = Vec::new();

    while let Some(ch) = c.peek(0) {
        let (line, col) = (c.line, c.col);
        // Line comments
        if ch == b'#' && lang == Lang::PythonLike {
            c.skip_line();
            continue;
        }
        if ch == b'/' && c.peek(1) == Some(b'/') && lang != Lang::PythonLike {
            c.skip_line();
            continue;
        }
        // Block comments
        if ch == b'/' && c.peek(1) == Some(b'*') && lang != Lang::PythonLike {
            c.bump();
            c.bump();
            let mut depth = 1usize;
            while c.i < c.b.len() && depth > 0 {
                if c.peek(0) == Some(b'/') && c.peek(1) == Some(b'*') {
                    c.bump();
                    c.bump();
                    depth += 1;
                } else if c.peek(0) == Some(b'*') && c.peek(1) == Some(b'/') {
                    c.bump();
                    c.bump();
                    depth -= 1;
                } else {
                    c.bump();
                }
            }
            if depth > 0 {
                return Some((line, col, "unterminated block comment".to_string()));
            }
            continue;
        }
        // Rust raw strings: r"..." / r#"..."# / br#"..."#
        if lang == Lang::Rust && (ch == b'r' || ch == b'b') {
            let prev_ident = c.i > 0 && (c.b[c.i - 1].is_ascii_alphanumeric() || c.b[c.i - 1] == b'_');
            if !prev_ident {
                let mut j = c.i;
                if c.b[j] == b'b' {
                    j += 1;
                }
                if c.b.get(j) == Some(&b'r') {
                    j += 1;
                    let mut hashes = 0usize;
                    while c.b.get(j + hashes) == Some(&b'#') {
                        hashes += 1;
                    }
                    if c.b.get(j + hashes) == Some(&b'"') {
                        for _ in 0..(j + hashes + 1 - c.i) {
                            c.bump();
                        }
                        let mut end = vec![b'"'];
                        end.extend(std::iter::repeat(b'#').take(hashes));
                        if let Some(e) = c.skip_until(&end, line, col, "raw string") {
                            return Some(e);
                        }
                        continue;
                    }
                }
            }
        }
        // Strings
        if ch == b'"' || ch == b'\'' || (ch == b'`' && lang == Lang::Script) {
            let triple = lang == Lang::PythonLike
                && (c.peek(1) == Some(ch) && c.peek(2) == Some(ch));
            if triple {
                let end = [ch, ch, ch];
                for _ in 0..3 {
                    c.bump();
                }
                if let Some(e) = c.skip_until(&end, line, col, "triple-quoted string") {
                    return Some(e);
                }
                continue;
            }
            if ch == b'\'' && lang == Lang::Rust {
                // Char literal or lifetime.
                let rest = &text[c.i + 1..];
                if let Some(first) = rest.chars().next() {
                    let after = first.len_utf8();
                    if first == '\\' {
                        // Escaped char literal: find closing quote on this line.
                        let mut j = c.i + 1;
                        let mut closed = false;
                        while j < c.b.len() && c.b[j] != b'\n' {
                            if c.b[j] == b'\\' {
                                j += 2;
                                continue;
                            }
                            if c.b[j] == b'\'' {
                                closed = true;
                                break;
                            }
                            j += 1;
                        }
                        if closed {
                            for _ in 0..(j + 1 - c.i) {
                                c.bump();
                            }
                            continue;
                        }
                    } else if first != '\'' && rest[after..].starts_with('\'') {
                        for _ in 0..(1 + after + 1) {
                            c.bump();
                        }
                        continue;
                    }
                }
                c.bump(); // lifetime tick, not a delimiter
                continue;
            }
            // Regular string literal.
            c.bump();
            let multiline = lang == Lang::Rust || ch == b'`';
            let mut closed = false;
            while let Some(k) = c.peek(0) {
                if k == b'\\' && lang != Lang::PythonLike {
                    c.bump();
                    c.bump();
                    continue;
                }
                if k == ch {
                    c.bump();
                    closed = true;
                    break;
                }
                if k == b'\n' && !multiline {
                    break;
                }
                c.bump();
            }
            if !closed {
                return Some((line, col, "unterminated string literal".to_string()));
            }
            continue;
        }
        // Delimiters
        match ch {
            b'(' | b'[' | b'{' => {
                stack.push((ch, line, col));
                c.bump();
            }
            b')' | b']' | b'}' => {
                c.bump();
                match stack.pop() {
                    Some((open, _, _)) if matching(open) == ch => {}
                    Some((open, oline, ocol)) => {
                        return Some((
                            line,
                            col,
                            format!(
                                "mismatched delimiter: '{}' opened at {}:{} closed by '{}'",
                                open as char, oline, ocol, ch as char
                            ),
                        ));
                    }
                    None => {
                        return Some((line, col, format!("unmatched closing '{}'", ch as char)));
                    }
                }
            }
            _ => {
                c.bump();
            }
        }
    }

    if let Some((open, oline, ocol)) = stack.pop() {
        return Some((oline, ocol, format!("unclosed '{}'", open as char)));
    }
    None
}

// ---------------------------------------------------------------------------
// Secret patterns (simple, deterministic, no regex engine)
// ---------------------------------------------------------------------------

const PEM_BEGIN: &str = "-----BEGIN";
const PEM_MARKERS: &[&str] = &["PRIVATE KEY-----", "OPENSSH PRIVATE KEY-----", "PGP PRIVATE KEY BLOCK"];

const PREFIX_RULES: &[(&str, &[&str], usize)] = &[
    ("github-token", &["ghp_", "gho_", "ghu_", "ghs_", "ghr_"], 20),
    ("github-token", &["github_pat_"], 20),
    ("api-key", &["sk-"], 20),
    ("slack-token", &["xoxb-", "xoxa-", "xoxp-", "xoxr-", "xoxs-"], 10),
];

const SENSITIVE_NAMES: &[&str] = &[
    "password",
    "passwd",
    "passphrase",
    "secret",
    "token",
    "api_key",
    "apikey",
    "api-key",
    "access_key",
    "accesskey",
    "private_key",
    "privatekey",
    "credential",
    "auth_key",
    "authkey",
];

const PLACEHOLDER_HINTS: &[&str] = &[
    "redacted",
    "placeholder",
    "changeme",
    "change_me",
    "example",
    "your_",
    "your-",
    "sample",
    "dummy",
    "xxxx",
    "****",
    "environ",
    "getenv",
    "process.env",
    "secretkeyref",
    "valuefrom",
    "todo",
    "fixme",
];

const TYPE_WORDS: &[&str] = &[
    "string", "str", "number", "integer", "boolean", "vec", "option", "list", "dict", "none", "null",
    "true", "false",
];

fn is_tok(b: u8) -> bool {
    b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.')
}

fn boundary_before(b: &[u8], i: usize) -> bool {
    i == 0 || !is_tok(b[i - 1])
}

fn scan_secrets(path: &Path, text: &str, findings: &mut Vec<Finding>) {
    for (idx, line) in text.lines().enumerate() {
        let ln = idx + 1;
        let b = line.as_bytes();

        if line.contains(PEM_BEGIN) && PEM_MARKERS.iter().any(|m| line.contains(m)) {
            let col = line.find(PEM_BEGIN).unwrap_or(0) + 1;
            findings.push(Finding::new(path, ln, col, "private-key", "private key block header"));
        }

        // AWS access key id: "AKIA" + 16 uppercase alphanumerics, token boundary.
        let mut pos = 0usize;
        while let Some(off) = line[pos..].find("AKIA") {
            let start = pos + off;
            let end = start + 20;
            if boundary_before(b, start)
                && end <= b.len()
                && b[start + 4..end].iter().all(|c| c.is_ascii_uppercase() || c.is_ascii_digit())
                && (end == b.len() || !b[end].is_ascii_alphanumeric())
            {
                findings.push(Finding::new(path, ln, start + 1, "aws-access-key", "AWS access key id pattern"));
            }
            pos = start + 4;
            if pos >= line.len() {
                break;
            }
        }

        // Prefixed token shapes.
        for &(rule, prefixes, min_tail) in PREFIX_RULES {
            'outer: for prefix in prefixes {
                let mut pos = 0usize;
                while let Some(off) = line[pos..].find(prefix) {
                    let start = pos + off;
                    if boundary_before(b, start) {
                        let mut total = prefix.len();
                        while start + total < b.len() && is_tok(b[start + total]) {
                            total += 1;
                        }
                        if total - prefix.len() >= min_tail {
                            findings.push(Finding::new(
                                path,
                                ln,
                                start + 1,
                                rule,
                                format!("possible {} token ({})", rule, prefix),
                            ));
                            break 'outer;
                        }
                    }
                    pos = start + 1;
                    if pos >= line.len() {
                        break;
                    }
                }
            }
        }

        // Authorization: Bearer <long token>
        let lower = line.to_ascii_lowercase();
        let mut pos = 0usize;
        while let Some(off) = lower[pos..].find("bearer ") {
            let mut j = pos + off + "bearer ".len();
            while j < b.len() && b[j] == b' ' {
                j += 1;
            }
            let start = j;
            while j < b.len() && is_tok(b[j]) {
                j += 1;
            }
            if j - start >= 20 {
                findings.push(Finding::new(path, ln, start + 1, "bearer-token", "long bearer token literal"));
            }
            pos = pos + off + 1;
            if pos >= line.len() {
                break;
            }
        }

        scan_assigned(path, ln, line, findings);
    }
}

fn read_value(line: &str, j: usize) -> Option<(String, bool)> {
    let b = line.as_bytes();
    if j >= b.len() {
        return None;
    }
    let q = b[j];
    if q == b'"' || q == b'\'' || q == b'`' {
        let mut k = j + 1;
        let mut val = String::new();
        while k < b.len() {
            if b[k] == b'\\' && k + 1 < b.len() {
                val.push(b[k] as char);
                val.push(b[k + 1] as char);
                k += 2;
                continue;
            }
            if b[k] == q {
                return Some((val, true));
            }
            val.push(b[k] as char);
            k += 1;
        }
        return Some((val, true));
    }
    let mut k = j;
    while k < b.len() && !matches!(b[k], b' ' | b'\t' | b',' | b';' | b'#' | b')' | b']' | b'}') {
        k += 1;
    }
    if k == j {
        return None;
    }
    Some((line[j..k].to_string(), false))
}

fn looks_literal_secret(value: &str, quoted: bool) -> bool {
    let v = value.trim();
    if v.len() < 8 {
        return false;
    }
    let lower = v.to_ascii_lowercase();
    if v.starts_with('<') || v.starts_with('$') || v.starts_with('%') || v.starts_with('{') {
        return false;
    }
    if PLACEHOLDER_HINTS.iter().any(|h| lower.contains(h)) {
        return false;
    }
    if !quoted {
        if v.contains("::") || v.chars().any(|c| "()[]{}<>&!".contains(c)) {
            return false;
        }
        if TYPE_WORDS.contains(&lower.as_str()) {
            return false;
        }
    }
    let first = lower.as_bytes()[0];
    if lower.bytes().all(|c| c == first) {
        return false;
    }
    lower.bytes().any(|c| c.is_ascii_alphanumeric())
}

fn scan_assigned(path: &Path, ln: usize, line: &str, findings: &mut Vec<Finding>) {
    let b = line.as_bytes();
    let mut i = 0usize;
    while i < b.len() {
        if b[i].is_ascii_alphabetic() || b[i] == b'_' {
            let start = i;
            i += 1;
            while i < b.len() && (b[i].is_ascii_alphanumeric() || matches!(b[i], b'_' | b'-' | b'.')) {
                i += 1;
            }
            let name = line[start..i].to_ascii_lowercase();
            let mut j = i;
            while j < b.len() && (b[j] == b' ' || b[j] == b'\t') {
                j += 1;
            }
            if j < b.len() && (b[j] == b'=' || b[j] == b':') {
                let next = b.get(j + 1).copied();
                if !matches!(next, Some(b'=') | Some(b'>') | Some(b':')) {
                    j += 1;
                    while j < b.len() && (b[j] == b' ' || b[j] == b'\t') {
                        j += 1;
                    }
                    if SENSITIVE_NAMES.iter().any(|s| name.contains(s)) {
                        if let Some((value, quoted)) = read_value(line, j) {
                            if looks_literal_secret(&value, quoted) {
                                findings.push(Finding::new(
                                    path,
                                    ln,
                                    start + 1,
                                    "assigned-secret",
                                    format!("possible literal secret assigned to '{}'", name),
                                ));
                            }
                        }
                    }
                }
            }
        } else {
            i += 1;
        }
    }
}
