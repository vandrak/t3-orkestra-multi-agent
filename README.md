<img src="docs/img/logo.svg" width="96" alt="t3-orkestra çok ajanlı orkestrasyon skill'i logosu">

# t3-orkestra: kodlama ajanları için çok ajanlı orkestrasyon skill'i

[English](README.en.md) | **Türkçe**

[![Rust CI](https://github.com/vandrak/t3-orkestra-multi-agent/actions/workflows/rust.yml/badge.svg)](https://github.com/vandrak/t3-orkestra-multi-agent/actions/workflows/rust.yml)
![Rust std-only](https://img.shields.io/badge/rust-std--only-DEA584)
[![Release](https://img.shields.io/github/v/release/vandrak/t3-orkestra-multi-agent)](https://github.com/vandrak/t3-orkestra-multi-agent/releases)
![Python optional](https://img.shields.io/badge/python-optional%20helper-3776AB)

**t3-orkestra, kodlama ajanı CLI'larında bir işin hangi ajana devredileceğini, ne kadar denetleneceğini ve döngünün ne zaman duracağını tanımlayan açık kaynaklı bir Agent Skills paketidir (`SKILL.md`).** Çok ajanlı çalışmada maliyeti denetim altında tutmak isteyen geliştiriciler için yazıldı: sürücü, danışman, işçi ve denetçi rolleri, ucuzdan pahalıya yedekleme sırası, dört denetim seviyesi, en fazla 3 turluk döngü ve işçi brif şablonu içerir. Birincil yardımcı CLI, sıfır harici crate ile derlenen saf `std` Rust ikilisi **`orkestra-gate`**'tir (statik v1.1.0 Release ikilileri). İsteğe bağlı Python 3.9+ betikleri (`plan.py`, `chains.py`, `lanes.py` ve kopyalama yardımcısı `kur.py`) standart kütüphaneyle çalışan ikincil yardımcılardır. T3 Code için yazıldı; Claude Code, Codex CLI, Gemini CLI, OpenCode, Cursor, Copilot CLI ve Antigravity için kurulum yolları hazırdır. Model adı dayatmaz.

![Sürücü, işçiler ve denetçi akışı](docs/img/overview.svg)

## İçindekiler

- [Nedir ve ne işe yarar?](#nedir-ve-ne-işe-yarar)
- [Hangi ajanlarla çalışır?](#hangi-ajanlarla-çalışır)
- [Hızlı kurulum: Rust birincil (v1.1.0)](#hızlı-kurulum-rust-birincil-v110)
- [Kısa kullanım örneği](#kısa-kullanım-örneği)
- [orkestra-gate (saf std Rust CLI)](#orkestra-gate-saf-std-rust-cli)
- [Nasıl çalışır?](#nasıl-çalışır)
- [Sınırlar](#sınırlar)
- [Sık sorulan sorular](#sık-sorulan-sorular)
- [Test](#test)
- [Geliştiren](#geliştiren)
- [Lisans](#lisans)

## Nedir ve ne işe yarar?

Birden fazla alt ajan açabilen bir kodlama aracında her işi en güçlü modele vermek pahalıdır; her işi en ucuza vermek ise kaliteyi düşürür. Skill, ana oturuma şu kararları yazılı kural olarak verir:

- Ne zaman kendisi yapar, ne zaman devreder (bölüm 1).
- Planlama katmanı (danışman) ile uygulama katmanı (işçi) nasıl ayrılır, denetçi hangi model ailesinden olur (bölüm 2).
- Kota, hız sınırı ya da yetki hatasında zincirde sıradaki hedefe nasıl geçilir (bölüm 3).
- Her devir için brif neleri taşır: `owns`, `must not touch`, `done means`, `output` (bölüm 5).
- Değişikliğin boyutuna göre hangi denetim seviyesi uygulanır: 0'dan 3'e (bölüm 7).
- İş bölümü planı başlamadan nasıl denetlenir, token tahmini bütçeyi aşarsa ne olur (bölüm 8).
- Paralel yazan işçiler nasıl ayrılır: işçi başına bir git worktree, durum panosu ve toplama kapısı (bölüm 9).
- Bir döngü en fazla 3 tur sürer, sonra durup rapor verir (bölüm 10).

Skill bir yönerge dosyasıdır. Kuralları zorlayan bir çalışma zamanı değildir; yanında yalnızca üç küçük yardımcı betik gelir (aşağıda).

## Hangi ajanlarla çalışır?

Skill, `SKILL.md` biçimini okuyan araçlarda kullanılır. İsteğe bağlı Python kopyalama yardımcısı `kur.py` aşağıdaki hedefler için kurulum yolunu bilir (asıl kurulum elle kopyalamayla da yapılır):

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

## Hızlı kurulum: Rust birincil (v1.1.0)

Birincil yardımcı CLI, `tools/orkestra-gate/` altındaki saf `std` Rust ikilisi **`orkestra-gate`**'tir (sıfır harici crate, çevrimdışı derlenir; v1.1.0 statik Release ikilileri). Skill klasörünü kopyalamak ve `orkestra-gate`'i çalıştırmak Python gerektirmez.

### 1. `orkestra-gate` ikilisini indir veya derle

```bash
# Linux x86_64 (statik musl) — v1.1.0 Release
base=https://github.com/vandrak/t3-orkestra-multi-agent/releases/download/v1.1.0
curl -LO "$base/orkestra-gate-v1.1.0-x86_64-unknown-linux-musl.tar.gz"
curl -LO "$base/SHA256SUMS.txt"
sha256sum -c SHA256SUMS.txt --ignore-missing
tar -xzf orkestra-gate-v1.1.0-x86_64-unknown-linux-musl.tar.gz
./orkestra-gate-v1.1.0-x86_64-unknown-linux-musl/orkestra-gate health --mock
```

```powershell
# Windows x86_64 (+crt-static) — v1.1.0 Release
$base = "https://github.com/vandrak/t3-orkestra-multi-agent/releases/download/v1.1.0"
Invoke-WebRequest "$base/orkestra-gate-v1.1.0-x86_64-pc-windows-msvc.zip" -OutFile orkestra-gate.zip
Invoke-WebRequest "$base/SHA256SUMS.txt" -OutFile SHA256SUMS.txt
Expand-Archive orkestra-gate.zip -DestinationPath .
.\orkestra-gate.exe health --mock
.\orkestra-gate.exe level0 .\skills\t3-orkestra
```

Kaynaktan derlemek için:

```bash
cd tools/orkestra-gate
cargo test --locked
cargo clippy --all-targets -- -D warnings
cargo build --release --locked
./target/release/orkestra-gate level0 ../../skills/t3-orkestra
```

### 2. Skill'i kur (Python gerekmez)

```bash
git clone https://github.com/vandrak/t3-orkestra-multi-agent t3-orkestra-multi-agent
cd t3-orkestra-multi-agent
mkdir -p ~/.agents/skills && cp -r skills/t3-orkestra ~/.agents/skills/   # ortak kullanıcı yolu
# veya yalnız bu proje (Claude Code): mkdir -p .claude/skills && cp -r skills/t3-orkestra .claude/skills/
```

Skill'in adı `t3-orkestra` olarak kalır; yalnız GitHub deposunun adı `t3-orkestra-multi-agent`'tır.

**İsteğe bağlı Python 3.9+ (yalnızca skill kopyalama betiği `kur.py` için):** Skill kurulumu ve `orkestra-gate` Python gerektirmez. `kur.py` yalnızca `skills/t3-orkestra` klasörünü seçilen aracın skill klasörüne kopyalayan isteğe bağlı bir yardımcıdır ve Python 3.9 veya üstü (standart kütüphane) ister. Elle kopyalamak yerine kullanmak isterseniz:

```bash
python kur.py --list                      # hangi araç için nereye kurulur
python kur.py --hedef agents --scope user # ortak ~/.agents/skills yolu (çoğu araç okur)
python kur.py --hedef claude --dest .     # yalnız bu projeye (Claude Code)
```

`--hedef` değerleri: `claude`, `codex`, `gemini`, `opencode`, `cursor`, `copilot`, `antigravity`, `agents`. `--dry-run` yalnız ne yapacağını gösterir, `--force` farklı dosyanın üstüne yazar.

## Kısa kullanım örneği

![plan.py ve chains.py gerçek çıktısı](docs/img/demo.svg)

1. Önce Rust kapısını çalıştırın (Python gerekmez): `./orkestra-gate health --mock` ve `./orkestra-gate level0 ~/.agents/skills/t3-orkestra`. Ardından kurulu skill klasöründe örnek zincir dosyasını kopyalayıp kendi sağlayıcılarınızı yazın (`<...>` yer tutucularını değiştirin):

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

   Her hata hedefin ölmüş olduğu anlamına gelmez. `classify` bir hata metnini karara çevirir:

   ```bash
   python scripts/chains.py classify "HTTP 429 Too Many Requests" --attempt 1
   # {"class": "rate", "action": "retry", "wait_seconds": 30}
   ```

   Hız sınırı, zaman aşımı ve aşırı yük aynı hedefte beklemeyle yeniden denenir (en fazla 2 kez, bekleme sırayla 10 ve 30 sn). Kota, yetki ve bilinmeyen model hatasında hedef atlanır. Tanınmayan hatada `stop` döner: raporlayın, tahmin yürütmeyin.

3. Ajan aracınızda "bunu ajanlara dağıt", "delege et" ya da "orchestrate this" deyin. Skill devreye girer ve brifleri, denetim seviyesini ve yedekleme sırasını bu kurallara göre yönetir.

İşleri başlatmadan önce bölümü `plan.json` olarak yazın ve denetleyin:

```bash
python scripts/plan.py check plan.json
# wave 1: api, docs
# wave 2: tests
# wave 3: review
# estimated tokens: 130000 (verifier 20000, worker 110000)
# OVER BUDGET: 130000 > 120000; shrink scope or move work to a cheaper tier
```

`check`, döngüsel ya da bilinmeyen `depends_on`'ı, `owns` veya `done_means` taşımayan işçiyi ve aynı anda çalışabilen ama kesişen yolların sahibi olan görevleri reddeder. Dalgalar (aynı dalgadaki görevler paralel koşar) ve token tahmini yazdırılır; `budget.max_tokens` aşılırsa çıkış kodu 2 olur. İsteğe bağlı `rates` rol başına göreli ağırlıktır, para birimi değildir. Tahminler sürücünün kendi kestirimidir; işten sonra gerçek kullanımla karşılaştırın. `plan.py lanes plan.json --wave 1` bir dalgayı `lanes.json`'a çevirir.

Paralel yazan işçiler için `lanes.json` yazın (`{"gate": "<komut>", "lanes": [{"name": "a", "owns": ["src/a/"]}]}`) ve `scripts/lanes.py` kullanın: `check` çakışan `owns` yollarını reddeder, `create` her şerit için git worktree açar, `collect` her şeridin commit'ini ana dala cherry-pick eder (sınır dışı dosya, kirli şerit, çakışma ve kapı hatasında atlar), `status` her şeridin durumunu gösterir (`working`, `uncommitted`, `ready`, `outside-owns`, `picked`, `missing`), `clean` worktree'leri kaldırır. Betik hiçbir zaman push etmez.

## orkestra-gate (saf std Rust CLI)

`tools/orkestra-gate/` içindeki `orkestra-gate`, sıfır harici crate ile derlenen küçük bir yardımcıdır (yalnızca Rust standart kütüphanesi; çevrimdışı derlenir). Skill'in en ucuz kontrollerini belirleyici (deterministic) hale getirir.

![orkestra-gate akışı: health -> route -> level0 gate -> exit 0/1/2](docs/img/orkestra-gate.svg)

- `health --mock`: örnek sağlayıcı yoklamalarını 0 tekrarla sınıflandırır (`200` ok/use, `503` transient/retry, `429` rate/retry, `401` auth/skip). Her sağlayıcı bir kez yoklanır; yeniden deneme kararı zincire bırakılır.
- `level0 <path>`: dosya veya klasörü tarar. JSON geçerliliği, ayraç dengesi (`.rs`, `.py`, `.js`, `.ts`, `.toml`) ve temel sır desenlerini (özel anahtar başlığı, bulut/API belirteci, bearer belirteci, parola/token/secret adına atanmış hazır değer; `<...>`, `${...}`, `***REDACTED***` gibi yer tutucular yok sayılır) denetler. Çıkış kodu: `0` temiz, `1` bulgu var, `2` kullanım/G/Ç hatası.

Derleme ve test:

```bash
cd tools/orkestra-gate
cargo test --locked
cargo clippy --all-targets -- -D warnings
cargo build --release --locked
```

Kullanım örnekleri:

```bash
# Sağlık ön-kontrolü (mock, 0 retry)
./target/release/orkestra-gate health --mock

# Seviye-0 kapı: dosya veya klasör tara
./target/release/orkestra-gate level0 ../../skills/t3-orkestra
```

Release binary (GitHub Releases, `v1.1.0+`): Linux için `orkestra-gate-<tag>-x86_64-unknown-linux-musl.tar.gz`, Windows için `orkestra-gate-<tag>-x86_64-pc-windows-msvc.zip` arşivini indirin, açın ve ikiliyi çalıştırın (Windows örneği):

```powershell
.\orkestra-gate.exe health --mock
.\orkestra-gate.exe level0 .\skills\t3-orkestra
```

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
- Maliyet veya kalite kazancı ölçülmedi. `plan.py` token tahminlerini sizin girdiğiniz sayılardan hesaplar, gerçek kullanımı okumaz.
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

### Plan denetimi ve hata sınıflandırması ne işe yarar?

Plan denetimi iş başlamadan, aynı dosyaya iki işçinin yazacağı planı yakalar; bunu çakışma çıktıktan sonra cherry-pick sırasında öğrenmekten ucuzdur. Sınıflandırma ise kota biten hedefi tekrar tekrar denemeyi, geçici hız sınırında da hedefi gereksiz yere değiştirmeyi önler.

## Test

```bash
python -m unittest discover -s tests
```

Windows üzerinde Python 3.14 ile çalıştırıldı. macOS ve Linux'ta denenmedi; `python` yoksa `python3` kullanın.

## Diğer araçlar

Aynı geliştiricinin yapay zekâ kodlama ajanları için açık kaynak araçları:

- [turkcelint](https://github.com/vandrak/turkcelint): Yapay zekâ Türkçe metni yeniden yazarken sayı, tarih, olumsuzluk ya da zorunluluk kaydıysa yakalar.
- [turkce-tetik](https://github.com/vandrak/turkce-tetik): Türkçe istemi kurulu skill'lerle eşleştirip ajana uygun skill'i söyleyen bağımlılıksız kanca.
- [hata-hafizasi-agent-memory](https://github.com/vandrak/hata-hafizasi-agent-memory): Ajanlar için yerel hata hafızası: hata, kök neden ve çözümü kaydeder, aynı hata dönünce gösterir.
- [oturum-devir-agent-handoff](https://github.com/vandrak/oturum-devir-agent-handoff): Bir ajan oturumunun kaldığı yerden başka oturumun ya da aracın HANDOFF.md ile devam etmesi.
- [skill-evrim-agent-skills](https://github.com/vandrak/skill-evrim-agent-skills): Kanıttan SKILL.md taslağı çıkarır; belirtim, sır ve bağlantı denetimi yapar, sürümlü paket üretir.
- [bayt-kanitli-re-reverse-engineering](https://github.com/vandrak/bayt-kanitli-re-reverse-engineering): Ajanların tersine mühendislik iddialarını (offset, struct, sağlama toplamı) dosya baytlarıyla doğrular.
- [kisa-video-kurgu-ffmpeg-shorts](https://github.com/vandrak/kisa-video-kurgu-ffmpeg-shorts): ffmpeg ile GPU gerektirmeden dikey kısa video (Shorts, Reels) kurgulayan skill ve CLI.

## Geliştiren

[Süleyman Arif Gürü](https://www.sektorpostasi.com/yazarlar/suleyman-arif-guru/), dijital pazarlama ve SEO uzmanı. Türkçe SEO, yapay zekâ araması ve ölçümleme üzerine yazılarını [Sektör Postası](https://www.sektorpostasi.com/)'nda yayımlıyor; diğer araçları için [github.com/vandrak](https://github.com/vandrak).

## Lisans

MIT, ayrıntı için [LICENSE](LICENSE). Sürüm geçmişi [CHANGELOG.md](CHANGELOG.md) dosyasında.
