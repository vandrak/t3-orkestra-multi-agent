//! Provider health pre-check: one probe per provider, zero retries.
//!
//! Classification mirrors the chain error classes of the skill: rate-limit
//! and transient errors tell the caller to move on (the chain decides the
//! retry/skip policy), auth errors skip the target, anything unrecognised
//! stops. The pre-check itself never repeats a probe.

/// Outcome class of a single provider probe.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Class {
    Ok,
    Auth,
    Rate,
    Transient,
    Other,
}

impl Class {
    pub fn name(self) -> &'static str {
        match self {
            Class::Ok => "ok",
            Class::Auth => "auth",
            Class::Rate => "rate",
            Class::Transient => "transient",
            Class::Other => "other",
        }
    }

    /// Suggested chain action; `retry` is deferred to the chain, never done here.
    pub fn action(self) -> &'static str {
        match self {
            Class::Ok => "use",
            Class::Auth => "skip",
            Class::Rate | Class::Transient => "retry",
            Class::Other => "stop",
        }
    }
}

/// Maps an HTTP status code to its health class. Zero-retry: pure function.
pub fn classify_status(code: u16) -> Class {
    match code {
        200..=299 => Class::Ok,
        401 | 403 => Class::Auth,
        429 => Class::Rate,
        500 | 502 | 503 | 504 => Class::Transient,
        _ => Class::Other,
    }
}

/// Result of one probe. `probes` is always 1 and `retries` always 0 here.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ProbeResult {
    pub provider: &'static str,
    pub status: u16,
    pub class: Class,
    pub probes: u32,
    pub retries: u32,
}

/// Deterministic mock probe set covering every classified status.
pub const MOCK_PROBES: &[(&str, u16)] = &[
    ("provider-a", 200),
    ("provider-b", 503),
    ("provider-c", 429),
    ("provider-d", 401),
];

/// Runs the mock pre-check: each provider is probed once, never retried.
pub fn mock_health() -> Vec<ProbeResult> {
    MOCK_PROBES
        .iter()
        .map(|&(provider, status)| ProbeResult {
            provider,
            status,
            class: classify_status(status),
            probes: 1,
            retries: 0,
        })
        .collect()
}

/// Number of providers that are usable right now.
pub fn usable_count(results: &[ProbeResult]) -> usize {
    results.iter().filter(|r| r.class == Class::Ok).count()
}

/// Renders one line per provider plus a summary line. Deterministic order.
pub fn render(results: &[ProbeResult]) -> String {
    let mut out = String::new();
    for r in results {
        out.push_str(&format!(
            "{} status={} class={} action={} probes={} retries={}\n",
            r.provider,
            r.status,
            r.class.name(),
            r.class.action(),
            r.probes,
            r.retries
        ));
    }
    let retries: u32 = results.iter().map(|r| r.retries).sum();
    out.push_str(&format!(
        "health: {} probes, {} usable, {} retries\n",
        results.len(),
        usable_count(results),
        retries
    ));
    out
}
