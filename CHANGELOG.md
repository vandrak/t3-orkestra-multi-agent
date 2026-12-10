# Changelog

Biçim [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) düzenindedir. / Format follows Keep a Changelog.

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
