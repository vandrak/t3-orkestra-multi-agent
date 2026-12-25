mod health;
mod level0;

use std::path::Path;
use std::process::ExitCode;

const USAGE: &str = "\
orkestra-gate — deterministic pre-checks for the t3-orkestra skill

USAGE:
    orkestra-gate health --mock
    orkestra-gate level0 <path>
    orkestra-gate --help
    orkestra-gate --version

COMMANDS:
    health --mock   Classify mock provider probes (200/503/429/401) with zero retries.
    level0 <path>   Scan a file or folder: JSON validity, delimiter balance, secret patterns.
                    Exit 0 clean, 1 findings, 2 usage or I/O error.
";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match run(&args) {
        Ok(code) => ExitCode::from(code),
        Err((code, message)) => {
            eprintln!("orkestra-gate: {}", message);
            ExitCode::from(code)
        }
    }
}

fn run(args: &[String]) -> Result<u8, (u8, &'static str)> {
    let cmd = match args.first().map(|s| s.as_str()) {
        Some(c) => c,
        None => {
            print!("{}", USAGE);
            return Ok(2);
        }
    };
    match cmd {
        "--help" | "-h" | "help" => {
            print!("{}", USAGE);
            Ok(0)
        }
        "--version" | "-V" => {
            println!("orkestra-gate {}", env!("CARGO_PKG_VERSION"));
            Ok(0)
        }
        "health" => run_health(&args[1..]),
        "level0" => run_level0(&args[1..]),
        _ => {
            eprintln!("orkestra-gate: unknown command '{}'\n\n{}", cmd, USAGE);
            Ok(2)
        }
    }
}

fn run_health(args: &[String]) -> Result<u8, (u8, &'static str)> {
    if args.len() != 1 || args[0] != "--mock" {
        return Err((2, "usage: orkestra-gate health --mock"));
    }
    let results = health::mock_health();
    print!("{}", health::render(&results));
    if health::usable_count(&results) > 0 {
        Ok(0)
    } else {
        Ok(1)
    }
}

fn run_level0(args: &[String]) -> Result<u8, (u8, &'static str)> {
    if args.len() != 1 || args[0].starts_with("--") {
        return Err((2, "usage: orkestra-gate level0 <path>"));
    }
    let path = Path::new(&args[0]);
    match level0::scan_path(path) {
        Ok(report) => {
            for finding in &report.findings {
                println!("{}", finding.render());
            }
            println!(
                "level0: {} file(s) scanned, {} finding(s)",
                report.files,
                report.findings.len()
            );
            if report.findings.is_empty() {
                Ok(0)
            } else {
                Ok(1)
            }
        }
        Err(message) => {
            eprintln!("orkestra-gate: {}", message);
            Ok(2)
        }
    }
}
