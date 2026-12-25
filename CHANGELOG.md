# Changelog

Biçim [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) düzenindedir. / Format follows Keep a Changelog.

## [1.1.0] - Taslak / Draft (Unreleased)

### Eklendi / Added
- `tools/orkestra-gate/` (yeni / new): saf `std` Rust (sıfır harici crate, çevrimdışı derlenir) CLI. `orkestra-gate health --mock` sağlayıcı sağlık ön-kontrolünü 0 tekrarla sınıflandırır (`200` ok/use, `503` transient/retry, `429` rate/retry, `401` auth/skip); `orkestra-gate level0 <path>` JSON geçerliliği, ayraç dengesi ve basit sır desenlerini tarar, temizde `0`, bulguda `1`, kullanım/GÇ hatasında `2` döner. / Zero-retry health classification and deterministic Level-0 gate.
- `skills/t3-orkestra/SKILL.md` (v1.1.0): bölüm 13 — sağlık ön-kontrolü ve Seviye-0 kapı CLI'ı. / Section 13 describes the helper CLI.
- Testler: `cargo test` (`tools/orkestra-gate/`, 15 test). / 15 gate tests.

## [1.0.0] - 2026-12-10

İlk açık sürüm. / First public release.

### Eklendi / Added
- `skills/t3-orkestra/SKILL.md`: sürücü, danışman, işçi, denetçi rolleri; yedek zincirleri; dört denetim seviyesi; brif şablonu; en fazla 3 turluk döngü. / Roles, fallback chains, four verification levels, brief template, loops capped at 3 rounds.
- `scripts/chains.py`: `validate` ve `pick`; yeni `classify` hata metnini retry / skip / stop kararına çevirir. / `classify` turns an error text into a retry, skip or stop decision.
- `scripts/lanes.py`: `check`, `create`, `collect`, `clean`; yeni `status` şerit durum panosu (`working`, `uncommitted`, `ready`, `outside-owns`, `picked`, `missing`). / `status` is a lane status board.
- `scripts/plan.py` (yeni / new): `check` görev planını başlamadan denetler (döngü, bilinmeyen bağımlılık, eşzamanlı şeritlerde kesişen `owns`), dalgaları ve token tahminini yazar, `budget.max_tokens` aşılırsa 2 ile çıkar; `lanes` bir dalgayı `lanes.json`'a çevirir. / Validates the task split, prints waves and token estimate, exits 2 over budget.
- `kur.py`: `claude`, `codex`, `gemini`, `opencode`, `cursor`, `copilot`, `antigravity`, `agents` hedefleri. / Installer targets.
- `AGENTS.md`, iki dilli README, `docs/img/` görselleri. / Bilingual README and images.
- Testler: `python -m unittest discover -s tests`.
