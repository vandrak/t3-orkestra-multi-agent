<img src="docs/img/logo.svg" width="96" alt="t3-orkestra logo">

# t3-orkestra

**Hangi işin kime devredileceğini, ne kadar denetleneceğini ve döngünün ne zaman duracağını tanımlayan skill.**

[English](README.en.md)

Rol zinciri (sürücü, danışman, işçi, denetçi), ucuzdan pahalıya yedekleme sırası, 4 denetim seviyesi, en fazla 3 turluk döngü ve işçi brif şablonu. T3 Code için yazıldı. Alt ajan açabilen başka araçlarda da kullanılabilir. Model adı dayatmaz.

![Sürücü → İşçiler → Denetçi](docs/img/overview.svg)

## Kurulum

```bash
git clone https://github.com/vandrak/t3-orkestra
cd t3-orkestra
python kur.py --list                      # hangi araç için nereye kurulur
python kur.py --hedef agents --scope user # ortak ~/.agents/skills yolu (çoğu araç okur)
python kur.py --hedef claude --dest .     # yalnız bu projeye
```

`--hedef`: `claude`, `codex`, `gemini`, `opencode`, `cursor`, `copilot`, `antigravity`, `agents`. `--dry-run` yalnız gösterir, `--force` farklı dosyanın üstüne yazar. Elle kurmak isterseniz `skills/t3-orkestra` klasörünü aracın skill klasörüne kopyalayın.

### Araç uyumu

| Araç | Skill yolu (proje / kullanıcı) | Alt ajan | Alt ajan yoksa (`spawn: cli`) |
|---|---|---|---|
| T3 Code | aracın skill klasörü | `delegate_task` | - |
| Claude Code | `.claude/skills` / `~/.claude/skills` | var | `claude -p` |
| Codex CLI | `.agents/skills` / `~/.agents/skills` | sürüme bağlı | `codex exec` |
| Gemini CLI | `.gemini/skills` (`.agents/skills` takma adı) | sürüme bağlı | `gemini -p` |
| OpenCode | `.opencode/skills` (`.agents/skills`, `.claude/skills` da okunur) | `.opencode/agents/` | `opencode run` |
| Cursor | `.cursor/skills`, `.agents/skills` | aracın kendi ajanı | kabuktan başka CLI |
| Copilot CLI | `.github/skills`, `.agents/skills` | aracın kendi ajanı | kabuktan başka CLI |
| Antigravity | `.agents/skills` | aracın kendi ajanı | kabuktan başka CLI |

Yolları ve komutları 09.12.2026'da resmî belgelerden doğruladım; araçlar hızlı değiştiği için kendi aracınızın belgesi esastır. Alt ajan kavramı olmayan araçta her işçi ayrı bir süreç olarak, kendi git worktree'sinde başlatılır (`scripts/lanes.py`).

Sonra "bunu ajanlara dağıt" deyin.

Gereken: Python 3.8+ (yardımcı betikler için, yalnız standart kütüphane) ve bir ajan aracı.

## Ayar

Kurulu klasörde örnek dosyayı kopyalayın ve kendi sağlayıcılarınızı yazın:

```bash
cd ~/.claude/skills/t3-orkestra
cp chains.example.json chains.json
```

Sıra yedekleme sırasıdır. `private_ok: false` olan hedefe yalnız herkese açık kod gider. `chains.json` dosyasına API anahtarı yazmayın.


Doğrulama ve yedekleme sırası:

```bash
python skills/t3-orkestra/scripts/chains.py validate
python skills/t3-orkestra/scripts/chains.py pick --role worker --skip saglayici:model --private
```

Paralel yazan işçiler için `scripts/lanes.py`: `check` çakışan `owns` yollarını reddeder, `create` her şerit için git worktree açar, `collect` her şeridin commit'ini ana dala cherry-pick eder (sınır dışı dosya, kirli şerit, çakışma ve kapı hatasında atlar), `clean` worktree'leri kaldırır.

## Sınırlar

- Yönerge dosyasıdır, kuralları zorlayan bir çalışma zamanı değildir. Betikler yalnız zincir dosyasını ve git şeritlerini denetler.
- Maliyet veya kalite kazancı ölçülmedi.
- Claude Code, Codex CLI, Gemini CLI, OpenCode gibi araçlarda yalnız yol ve komut biçimi belgelerden doğrulandı; uçtan uca ajan çalıştırması yapılmadı.

## Test

```bash
python -m unittest discover -s tests
```

Windows üzerinde Python 3.14 ile çalıştırıldı. macOS ve Linux'ta denenmedi; `python` yoksa `python3` kullanın.

## Lisans

MIT
