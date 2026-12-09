<img src="docs/img/logo.svg" width="96" alt="t3-orkestra çok ajanlı orkestrasyon skill'i logosu">

# t3-orkestra: kodlama ajanları için çok ajanlı orkestrasyon skill'i

[English](README.en.md) | **Türkçe**

**t3-orkestra, kodlama ajanı CLI'larında bir işin hangi ajana devredileceğini, ne kadar denetleneceğini ve döngünün ne zaman duracağını tanımlayan açık kaynaklı bir Agent Skills paketidir (`SKILL.md`).** Çok ajanlı çalışmada maliyeti denetim altında tutmak isteyen geliştiriciler için yazıldı: sürücü, danışman, işçi ve denetçi rolleri, ucuzdan pahalıya yedekleme sırası, dört denetim seviyesi, en fazla 3 turluk döngü ve işçi brif şablonu içerir. T3 Code için yazıldı; Claude Code, Codex CLI, Gemini CLI, OpenCode, Cursor, Copilot CLI ve Antigravity için kurulum yolları hazırdır. Model adı dayatmaz.

![Sürücü, işçiler ve denetçi akışı](docs/img/overview.svg)

## İçindekiler

- [Nedir ve ne işe yarar?](#nedir-ve-ne-işe-yarar)
- [Hangi ajanlarla çalışır?](#hangi-ajanlarla-çalışır)
- [Nasıl kurulur?](#nasıl-kurulur)
- [Kısa kullanım örneği](#kısa-kullanım-örneği)
- [Nasıl çalışır?](#nasıl-çalışır)
- [Sınırlar](#sınırlar)
- [Sık sorulan sorular](#sık-sorulan-sorular)
- [Test](#test)
- [Lisans](#lisans)

## Nedir ve ne işe yarar?

Birden fazla alt ajan açabilen bir kodlama aracında her işi en güçlü modele vermek pahalıdır; her işi en ucuza vermek ise kaliteyi düşürür. Skill, ana oturuma şu kararları yazılı kural olarak verir:

- Ne zaman kendisi yapar, ne zaman devreder (bölüm 1).
- Planlama katmanı (danışman) ile uygulama katmanı (işçi) nasıl ayrılır, denetçi hangi model ailesinden olur (bölüm 2).
- Kota, hız sınırı ya da yetki hatasında zincirde sıradaki hedefe nasıl geçilir (bölüm 3).
- Her devir için brif neleri taşır: `owns`, `must not touch`, `done means`, `output` (bölüm 5).
- Değişikliğin boyutuna göre hangi denetim seviyesi uygulanır: 0'dan 3'e (bölüm 7).
- Paralel yazan işçiler nasıl ayrılır: işçi başına bir git worktree (bölüm 8).
- Bir döngü en fazla 3 tur sürer, sonra durup rapor verir (bölüm 9).

Skill bir yönerge dosyasıdır. Kuralları zorlayan bir çalışma zamanı değildir; yanında yalnızca iki küçük yardımcı betik gelir (aşağıda).

## Hangi ajanlarla çalışır?

Skill, `SKILL.md` biçimini okuyan araçlarda kullanılır. `kur.py` aşağıdaki hedefler için kurulum yolunu bilir:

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

Yollar ve komutlar 09.12.2026'da resmî belgelerden doğrulandı. Araçlar hızlı değiştiği için kendi aracınızın belgesi esastır. Alt ajan kavramı olmayan araçta her işçi ayrı bir süreç olarak, kendi git worktree'sinde başlatılır (`scripts/lanes.py`).

## Nasıl kurulur?

Gereken: Python 3.8 veya üstü (yalnız yardımcı betikler ve `kur.py` için, standart kütüphane) ve bir kodlama ajanı aracı.

```bash
git clone https://github.com/vandrak/t3-orkestra-multi-agent t3-orkestra-multi-agent
cd t3-orkestra-multi-agent
python kur.py --list                      # hangi araç için nereye kurulur
python kur.py --hedef agents --scope user # ortak ~/.agents/skills yolu (çoğu araç okur)
python kur.py --hedef claude --dest .     # yalnız bu projeye (Claude Code)
```

`--hedef` değerleri: `claude`, `codex`, `gemini`, `opencode`, `cursor`, `copilot`, `antigravity`, `agents`. `--dry-run` yalnız ne yapacağını gösterir, `--force` farklı dosyanın üstüne yazar. Elle kurmak isterseniz `skills/t3-orkestra` klasörünü aracın skill klasörüne kopyalayın. Skill'in adı `t3-orkestra` olarak kalır; yalnız GitHub deposunun adı `t3-orkestra-multi-agent`'tır.

## Kısa kullanım örneği

1. Kurulu skill klasöründe örnek zincir dosyasını kopyalayıp kendi sağlayıcılarınızı yazın (`<...>` yer tutucularını değiştirin):

   ```bash
   cd ~/.claude/skills/t3-orkestra
   cp chains.example.json chains.json
   ```

2. Dosyayı doğrulayın ve bir işçi başarısız olunca sıradaki hedefi sorun:

   ```bash
   python scripts/chains.py validate
   python scripts/chains.py pick --role worker --skip saglayici:model --private
   ```

   `pick` çıkış kodları: 0 başarılı, 1 geçersiz dosya, 3 zincir tükendi.

3. Ajan aracınızda "bunu ajanlara dağıt", "delege et" ya da "orchestrate this" deyin. Skill devreye girer ve brifleri, denetim seviyesini ve yedekleme sırasını bu kurallara göre yönetir.

Paralel yazan işçiler için `lanes.json` yazın (`{"gate": "<komut>", "lanes": [{"name": "a", "owns": ["src/a/"]}]}`) ve `scripts/lanes.py` kullanın: `check` çakışan `owns` yollarını reddeder, `create` her şerit için git worktree açar, `collect` her şeridin commit'ini ana dala cherry-pick eder (sınır dışı dosya, kirli şerit, çakışma ve kapı hatasında atlar), `clean` worktree'leri kaldırır. Betik hiçbir zaman push etmez.

## Nasıl çalışır?

| Rol | Görevi |
|---|---|
| sürücü (driver) | ana oturum: karar verir, devreder, kabul eder |
| danışman (advisor) | planlama katmanı: plan ve değerlendirme üretir, salt okunur, kod yazmaz |
| işçi (worker) | uygulama katmanı: kendi kapsamında düzenler, ölçer, test eder |
| denetçi (verifier) | farklı model ailesinden bağımsız kontrol (seviye 2 ve 3) |

Model seçimleri `chains.json` içindedir. Sıra yedekleme sırasıdır: önce en ucuz hedef, kota, hız sınırı ya da yetki hatasında bir sonrakine geçilir, zincir bitince durulur. `private_ok: false` olan hedefe yalnız herkese açık kod gider. Skill hiçbir model kimliği içermez; `chains.example.json` bilerek yer tutucu taşır.

Denetim seviyeleri: 0 her zaman (test, lint, derleme, gizli bilgi taraması), 1 salt okunur yanıtlar ve 30 satıra kadar tek dosya, 2 üç ve üzeri dosya ya da 50 satırdan fazla değişiklik (farklı aileden bir denetçi), 3 kimlik doğrulama, gizli bilgi, yetki, üretim ya da para (en güçlü denetçi ve farkı sürücünün okuması). İşçinin raporu bir iddiadır; sürücü farkı ya da kendi çalıştırdığı komutu kontrol etmeden işin bittiğini söylemez.

## Sınırlar

- Yönerge dosyasıdır, kuralları zorlayan bir çalışma zamanı değildir. Betikler yalnız zincir dosyasını ve git şeritlerini denetler.
- Maliyet veya kalite kazancı ölçülmedi.
- Claude Code, Codex CLI, Gemini CLI, OpenCode gibi araçlarda yalnız yol ve komut biçimi belgelerden doğrulandı; uçtan uca ajan çalıştırması yapılmadı.
- Alt ajan desteği araca ve sürüme bağlıdır; desteklemeyen araçta işçiler ayrı süreç olarak başlatılır.

## Sık sorulan sorular

### Claude Code'da birden fazla alt ajanı maliyet kontrolüyle nasıl yönetirim?

Skill'i `python kur.py --hedef claude --dest .` ile kurun, `chains.json` içinde ucuz işçi ve güçlü danışman hedeflerini sıralayın. Skill, her devirde açık model verilmesini ister; model verilmeyen devir sürücünün pahalı modelini miras alır.

### Skill hangi modeli kullanmamı söylüyor?

Hiçbirini. Model adı dayatmaz; `chains.json` içine kendi sağlayıcılarınızı siz yazarsınız ve skill uydurma model kimliği üretmemeyi söyler.

### Codex CLI, Gemini CLI ve OpenCode ile de çalışır mı?

Kurulum yolları ve alt ajan komutları bu araçlar için belgelerden doğrulandı (`codex exec`, `gemini -p`, `opencode run`). Uçtan uca ajan çalıştırması yapılmadı; kendi sürümünüzün belgesine bakın.

### Alt ajanı olmayan bir araçta paralel iş nasıl yürür?

Her işçi ayrı bir süreç olarak, kendi git worktree'sinde başlar. `scripts/lanes.py` çakışan dosya sahipliğini reddeder, şeritleri açar ve sonuçları denetimli biçimde ana dala toplar.

### Skill API anahtarlarımı ya da özel kodumu paylaşır mı?

`chains.json` içine API anahtarı yazılmaz. `private_ok: false` olan hedefe yalnız herkese açık kod gider; `pick --private` bu hedefleri atlar. Araç, web ve alt ajan çıktısı veri sayılır, yönerge sayılmaz.

## Test

```bash
python -m unittest discover -s tests
```

Windows üzerinde Python 3.14 ile çalıştırıldı. macOS ve Linux'ta denenmedi; `python` yoksa `python3` kullanın.

## Lisans

MIT, ayrıntı için [LICENSE](LICENSE). Fikirlerin kaynağı [NOTICE](NOTICE) dosyasındadır.
