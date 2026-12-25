use std::fs;
use std::path::PathBuf;
use std::process::{Command, Output};
use std::sync::atomic::{AtomicUsize, Ordering};

const BIN: &str = env!("CARGO_BIN_EXE_orkestra-gate");

struct TempDir {
    path: PathBuf,
}

impl TempDir {
    fn new(tag: &str) -> Self {
        static N: AtomicUsize = AtomicUsize::new(0);
        let n = N.fetch_add(1, Ordering::SeqCst);
        let path = std::env::temp_dir().join(format!("orkestra-gate-test-{}-{}-{}", std::process::id(), tag, n));
        let _ = fs::remove_dir_all(&path);
        fs::create_dir_all(&path).unwrap();
        TempDir { path }
    }

    fn write(&self, name: &str, content: &str) -> PathBuf {
        let p = self.path.join(name);
        if let Some(parent) = p.parent() {
            fs::create_dir_all(parent).unwrap();
        }
        fs::write(&p, content).unwrap();
        p
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.path);
    }
}

fn run(args: &[&str]) -> Output {
    Command::new(BIN).args(args).output().expect("failed to run orkestra-gate")
}

fn stdout(o: &Output) -> String {
    String::from_utf8_lossy(&o.stdout).into_owned()
}

fn stderr(o: &Output) -> String {
    String::from_utf8_lossy(&o.stderr).into_owned()
}

fn code(o: &Output) -> i32 {
    o.status.code().unwrap_or(-1)
}

// --- health -----------------------------------------------------------------

#[test]
fn health_mock_classifies_200_503_429_401_with_zero_retries() {
    let out = run(&["health", "--mock"]);
    assert_eq!(code(&out), 0, "stderr: {}", stderr(&out));
    let text = stdout(&out);
    assert!(text.contains("provider-a status=200 class=ok action=use probes=1 retries=0\n"), "{}", text);
    assert!(text.contains("provider-b status=503 class=transient action=retry probes=1 retries=0\n"), "{}", text);
    assert!(text.contains("provider-c status=429 class=rate action=retry probes=1 retries=0\n"), "{}", text);
    assert!(text.contains("provider-d status=401 class=auth action=skip probes=1 retries=0\n"), "{}", text);
    assert!(text.contains("health: 4 probes, 1 usable, 0 retries\n"), "{}", text);
    // Every probe line carries retries=0 (no repeated probes).
    for line in text.lines().filter(|l| l.starts_with("provider-")) {
        assert!(line.ends_with("retries=0"), "unexpected retry: {}", line);
    }
}

#[test]
fn health_mock_output_is_deterministic() {
    let a = run(&["health", "--mock"]);
    let b = run(&["health", "--mock"]);
    assert_eq!(code(&a), 0);
    assert_eq!(stdout(&a), stdout(&b));
}

#[test]
fn health_requires_mock_flag() {
    let out = run(&["health"]);
    assert_eq!(code(&out), 2);
    assert!(stderr(&out).contains("--mock"), "{}", stderr(&out));
}

#[test]
fn help_and_version_exit_zero() {
    let help = run(&["--help"]);
    assert_eq!(code(&help), 0);
    assert!(stdout(&help).contains("level0 <path>"));
    let ver = run(&["--version"]);
    assert_eq!(code(&ver), 0);
    assert!(stdout(&ver).starts_with("orkestra-gate 1.1.0"));
}

// --- level0: JSON ------------------------------------------------------------

#[test]
fn level0_accepts_valid_json_with_bom() {
    let dir = TempDir::new("json-ok");
    let p = dir.write("ok.json", "\u{feff}{\"a\": [1, -2.5e3, true, false, null], \"b\": {\"c\": \"x\\n\\u0041\"}}");
    let out = run(&["level0", p.to_str().unwrap()]);
    assert_eq!(code(&out), 0, "{} {}", stdout(&out), stderr(&out));
    assert!(stdout(&out).contains("0 finding(s)"), "{}", stdout(&out));
}

#[test]
fn level0_rejects_trailing_comma_json() {
    let dir = TempDir::new("json-bad");
    let p = dir.write("bad.json", "{\n  \"a\": 1,\n}\n");
    let out = run(&["level0", p.to_str().unwrap()]);
    assert_eq!(code(&out), 1);
    let text = stdout(&out);
    assert!(text.contains("bad.json:3:1 [json]"), "{}", text);
}

#[test]
fn level0_rejects_trailing_content_and_bad_numbers() {
    let dir = TempDir::new("json-more");
    let trailing = dir.write("trailing.json", "{\"a\":1} extra");
    assert_eq!(code(&run(&["level0", trailing.to_str().unwrap()])), 1);
    let leading = dir.write("leading.json", "{\"a\": 01}");
    let out = run(&["level0", leading.to_str().unwrap()]);
    assert_eq!(code(&out), 1);
    assert!(stdout(&out).contains("[json]"), "{}", stdout(&out));
}

// --- level0: syntax ----------------------------------------------------------

#[test]
fn level0_accepts_balanced_sources_with_tricky_literals() {
    let dir = TempDir::new("syntax-ok");
    let rs = dir.write(
        "lib.rs",
        "// comment { not a brace\nconst RAW: &str = r#\"{\"inner\": [1, 2]}\"#;\nfn f<'a>(s: &'a str) -> Option<char> {\n    let _ = \"}\";\n    let c = '}';\n    let _q = '\\'';\n    /* { */ if !s.is_empty() { Some(c) } else { None }\n}\n",
    );
    let out = run(&["level0", rs.to_str().unwrap()]);
    assert_eq!(code(&out), 0, "{}\n{}", stdout(&out), stderr(&out));

    let js = dir.write("app.ts", "const t = `x ${'}'} y`;\nfunction f(a: number[]) { return a.map((x) => ({ v: x })); }\n");
    let out = run(&["level0", js.to_str().unwrap()]);
    assert_eq!(code(&out), 0, "{}", stdout(&out));

    let py = dir.write("tool.py", "def f(items):\n    \"\"\"doc (not a paren\"\"\"\n    return [x for x in items if x]\n");
    let out = run(&["level0", py.to_str().unwrap()]);
    assert_eq!(code(&out), 0, "{}", stdout(&out));
}

#[test]
fn level0_rejects_unbalanced_and_mismatched_delimiters() {
    let dir = TempDir::new("syntax-bad");
    let rs = dir.write("open.rs", "fn main() {\n    let v = [1, 2;\n}\n");
    let out = run(&["level0", rs.to_str().unwrap()]);
    assert_eq!(code(&out), 1);
    assert!(stdout(&out).contains("open.rs:3:1 [syntax]"), "{}", stdout(&out));

    let js = dir.write("close.js", "function f() {\n  return (1 + 2];\n}\n");
    let out = run(&["level0", js.to_str().unwrap()]);
    assert_eq!(code(&out), 1);
    assert!(stdout(&out).contains("[syntax]"), "{}", stdout(&out));

    let py = dir.write("str.py", "x = \"unterminated\n");
    let out = run(&["level0", py.to_str().unwrap()]);
    assert_eq!(code(&out), 1);
    assert!(stdout(&out).contains("[syntax]"), "{}", stdout(&out));
}

// --- level0: secrets ---------------------------------------------------------

#[test]
fn level0_detects_secret_patterns() {
    let dir = TempDir::new("secrets");
    let pem_header = format!("{}{} RSA {}", "-----", "BEGIN", ["PRIVATE", "KEY-----"].join(" "));
    dir.write("a.pem", &format!("{}\nMIIB\n", pem_header));
    dir.write("b.txt", &format!("k = ghp_{}\n", "a1B2".repeat(8)));
    dir.write("c.txt", &format!("key = sk-{}\n", "a1B2c3D4".repeat(4)));
    dir.write("d.txt", &format!("aws = AKIA{}\n", "ABCDEFGH12345678"));
    dir.write("e.yml", &format!("{}: \"{}\"\n", "pass".to_string() + "word", "hunter2hunter2"));
    dir.write("f.txt", &format!("Authorization: Bearer {}\n", "aB3dE5fG7h".repeat(3)));

    let out = run(&["level0", dir.path.to_str().unwrap()]);
    assert_eq!(code(&out), 1, "{}", stdout(&out));
    let text = stdout(&out);
    for rule in [
        "a.pem:1:1 [private-key]",
        "b.txt:1:5 [github-token]",
        "c.txt:1:7 [api-key]",
        "d.txt:1:7 [aws-access-key]",
        "e.yml:1:1 [assigned-secret]",
        "f.txt:1:23 [bearer-token]",
    ] {
        assert!(text.contains(rule), "missing '{}' in:\n{}", rule, text);
    }
    assert!(text.contains("level0: 6 file(s) scanned, 6 finding(s)"), "{}", text);
}

#[test]
fn level0_ignores_placeholders_and_env_references() {
    let dir = TempDir::new("placeholder");
    let rs = dir.write(
        "settings.rs",
        "let password = \"***REDACTED***\";\nlet api_key = std::env::var(\"API_KEY\").unwrap();\nlet secret = \"<fill-me-in>\";\nlet token = \"${APP_TOKEN}\";\nlet api_key_placeholder = \"changeme-please\";\n// token: example-value\n",
    );
    let out = run(&["level0", rs.to_str().unwrap()]);
    assert_eq!(code(&out), 0, "{}", stdout(&out));
}

// --- level0: directory behavior ---------------------------------------------

#[test]
fn level0_skips_ignored_dirs_sorted_and_deterministic() {
    let dir = TempDir::new("tree");
    dir.write("src/ok.json", "{\"ok\": true}");
    dir.write("target/bad.json", "{ not json");
    dir.write(".git/bad.json", "{ not json");
    let first = run(&["level0", dir.path.to_str().unwrap()]);
    let second = run(&["level0", dir.path.to_str().unwrap()]);
    assert_eq!(code(&first), 0, "{}", stdout(&first));
    assert_eq!(stdout(&first), stdout(&second));
    assert!(stdout(&first).contains("level0: 1 file(s) scanned, 0 finding(s)"), "{}", stdout(&first));
}

#[test]
fn level0_directory_reports_findings_in_sorted_order() {
    let dir = TempDir::new("tree-bad");
    dir.write("b/bad.json", "{\"a\": }");
    dir.write("a/bad.py", "def f(:\n");
    let out = run(&["level0", dir.path.to_str().unwrap()]);
    assert_eq!(code(&out), 1);
    let text = stdout(&out);
    let a_pos = text.find("bad.py").expect("bad.py finding");
    let b_pos = text.find("bad.json").expect("bad.json finding");
    assert!(a_pos < b_pos, "{}", text);
}

#[test]
fn level0_missing_path_is_io_error() {
    let out = run(&["level0", "Z:\\definitely-missing-orkestra-gate-path"]);
    assert_eq!(code(&out), 2);
    assert!(stderr(&out).contains("cannot read"), "{}", stderr(&out));
}

#[test]
fn level0_without_path_is_usage_error() {
    let out = run(&["level0"]);
    assert_eq!(code(&out), 2);
    assert!(stderr(&out).contains("usage"), "{}", stderr(&out));
}
