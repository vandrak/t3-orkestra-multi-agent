<img src="docs/img/logo.svg" width="96" alt="t3-orkestra logo">

# t3-orkestra

**Hangi işin kime devredileceğini, ne kadar denetleneceğini ve döngünün ne zaman duracağını tanımlayan skill.**

[English](README.en.md)

Rol zinciri (sürücü, danışman, işçi, denetçi), ucuzdan pahalıya yedekleme sırası, 4 denetim seviyesi, en fazla 3 turluk döngü ve işçi brif şablonu. T3 Code için yazıldı. Alt ajan açabilen başka araçlarda da kullanılabilir. Model adı dayatmaz.

![Sürücü → İşçiler → Denetçi](docs/img/overview.svg)

## Kurulum

`skills/t3-orkestra` klasörünü aracınızın skill klasörüne kopyalayın:

```bash
git clone https://github.com/vandrak/t3-orkestra
mkdir -p ~/.claude/skills ~/.agents/skills
cp -r t3-orkestra/skills/t3-orkestra ~/.claude/skills/    # Claude Code
cp -r t3-orkestra/skills/t3-orkestra ~/.agents/skills/    # ~/.agents/skills okuyan araçlar (ör. Codex)
```

Windows PowerShell:

```powershell
git clone https://github.com/vandrak/t3-orkestra
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse t3-orkestra\skills\t3-orkestra "$HOME\.claude\skills\"
```

Sonra "bunu ajanlara dağıt" deyin.

Gereken: Alt ajan desteği olan bir ajan aracı.

## Ayar

Kurulu klasörde örnek dosyayı kopyalayın ve kendi sağlayıcılarınızı yazın:

```bash
cd ~/.claude/skills/t3-orkestra
cp chains.example.json chains.json
```

Sıra yedekleme sırasıdır. `private_ok: false` olan hedefe yalnız herkese açık kod gider. `chains.json` dosyasına API anahtarı yazmayın.

## Sınırlar

- Yönerge dosyasıdır, kuralları zorlayan bir çalışma zamanı değildir.
- Maliyet veya kalite kazancı ölçülmedi.
- T3 Code dışındaki araçlarda uçtan uca denenmedi.

## Test

```bash
python -m unittest discover -s tests
```

Windows üzerinde Python 3.14 ile çalıştırıldı. macOS ve Linux'ta denenmedi; `python` yoksa `python3` kullanın.

## Lisans

MIT
