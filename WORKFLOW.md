# WORKFLOW — Alur Kerja Lengkap

Panduan langkah demi langkah pakai bot ini: dari setup, validasi, deploy,
sampai evaluasi & iterasi. Pembagian jelas mana di **PC** mana di **VPS**.

> Lihat juga: `README.md` (konsep & strategi), `COMMANDS.md` (referensi perintah).

---

## Peta Besar

```
┌─────────────── PC / LAPTOP (berat, sesekali) ───────────────┐
│  Riset & validasi strategi pakai DATA HARGA dari exchange    │
│  • python -m src.ml.evaluate   (semua uji sekaligus)         │
│  • sweep / simulate / validate / benchmark / backtest        │
└──────────────────────────────────────────────────────────────┘
                          │ (kalau strategi OK → deploy)
                          ▼
┌─────────────── VPS (ringan, 24/7) ──────────────────────────┐
│  Bot hidup terus: scan → kirim sinyal Telegram → simpan DB   │
│  • python -m src.main run        (produksi)                  │
│  • python -m src.main trackrecord (rapor hasil live)         │
└──────────────────────────────────────────────────────────────┘
```

**Dua jenis data (jangan ketuker):**
| Data | Ada di mana | Untuk |
|---|---|---|
| Harga OHLCV (candle) | diambil dari exchange tiap jalan | evaluate, simulate, validate, benchmark |
| Track record (`signals.db`) | di VPS (sinyal nyata bot) | trackrecord |

→ **evaluate bisa langsung di PC** (ambil harga sendiri).
→ **trackrecord butuh `signals.db` dari VPS**.

---

## TAHAP 0 — Setup (sekali saja)

Di PC **dan** VPS (sama):
```bash
pip install -r requirements.txt
cp .env.example .env          # lalu isi token (lihat di bawah)
```

Isi `.env` minimal:
```
TELEGRAM_BOT_TOKEN=...    # dari @BotFather
TELEGRAM_CHAT_ID=...      # id chat/grup tujuan
DRY_RUN=true              # true = aman (belum kirim Telegram beneran)
```
LLM key (Anthropic/OpenAI/DeepSeek) opsional — tanpa itu bot tetap jalan.

---

## TAHAP 1 — Validasi & Analisis (di PC)

Satu perintah, semua uji sekaligus:
```powershell
python -m src.ml.evaluate --top 40 --tf 1d --limit 2500 --warmup 120
```

Tunggu beberapa menit. Baca **RINGKASAN VERDICT** di akhir:

| Baris | Arti | Aksi |
|---|---|---|
| Edge histori ✅ | strategi punya edge | lanjut Tahap 2 |
| Edge histori 🟡 | belum signifikan (sampel kurang) | boleh lanjut, hati-hati |
| Edge histori ⚠️ | sampel kecil | coba `--top 80` |
| Edge histori ❌ | rugi | jangan dipakai → Tahap 5 (tuning) |

> Di awal kemungkinan dapat 🟡/⚠️ karena data terbatas. Itu normal — bukan
> gagal. Bukti kuat hanya datang dari data live (Tahap 4).

---

## TAHAP 2 — Coba kirim sinyal (uji tampilan)

Sebelum produksi, pastikan Telegram-mu menerima dengan benar:
```bash
# set DRY_RUN=false di .env dulu
python -m src.main test-telegram   # cek koneksi (pesan singkat)
python -m src.main demo-signal     # contoh sinyal lengkap masuk Telegram
```

---

## TAHAP 3 — Deploy ke VPS (mulai 24/7)

### Upload kode
Pakai git (rapi) atau scp. `.gitignore` otomatis kecualikan `.env`,
`signals.db`, cache.
```bash
# contoh git
git clone <repo-url> /opt/kripto-trading
cd /opt/kripto-trading
pip install -r requirements.txt
cp .env.example .env && nano .env   # isi token LANGSUNG di VPS (jangan upload .env)
```

### Jalankan persisten (systemd)
```bash
sudo systemctl enable --now cryptobot     # file service ada di README bag. 4
journalctl -u cryptobot -f                # lihat log realtime
```
Bot mulai scan 4x/hari (07/13/19/01 WIB), kirim sinyal, simpan ke `signals.db`.

---

## TAHAP 4 — Pantau hasil nyata (rapor live)

Biarkan bot jalan berminggu-minggu. Cek rapor tiap ~1–2 minggu (atau tiap
~10 posisi closed):

**Cara A — langsung di VPS (paling gampang):**
```bash
python -m src.main trackrecord
```

**Cara B — copy DB ke PC lalu cek di PC:**
```powershell
scp user@vps-ip:/opt/kripto-trading/signals.db "D:\Code\kripto trading\vps_signals.db"
$env:DATABASE_URL="sqlite:///D:/Code/kripto trading/vps_signals.db"
python -m src.main trackrecord
```

Target: `n ≥ 30` **dan** CI bawah > 0 → ✅ edge terbukti live (baru boleh
pertimbangkan naikkan modal).

---

## TAHAP 5 — Iterasi (perbaiki bila perlu)

Kalau hasil kurang bagus, tuning di PC:
```powershell
python -m src.ml.sweep --top 8 --tf 4h --limit 4000 --quick   # cari parameter robust
```
Dapat parameter bagus (consistency ≥ 0.6) → **tulis ke `.env`**, lalu **verifikasi
ulang** sebelum deploy:
```bash
nano .env          # ubah ATR_SL_MULTIPLIER, MIN_RR, ADX_MIN, TRAIL_ATR_MULTIPLIER, dll
```
```powershell
python -m src.ml.evaluate --top 40 --tf 1d --limit 2500   # cek verdict pakai param BARU
```
Kalau verdict masih ✅/🟡 → terapkan di VPS:
```bash
nano .env                          # samakan dengan param yang sudah diverifikasi
sudo systemctl restart cryptobot   # tidak perlu ubah kode
```
Ulang dari Tahap 4.

> **SATU SUMBER = `.env`.** Sejak penyatuan config, `evaluate`/`simulate`/`backtest`
> membaca default dari `.env` yang SAMA dengan bot live. Jadi begitu kamu ubah
> `.env`, hasil evaluasi langsung mencerminkan parameter yang akan dipakai live —
> tak ada lagi celah "backtest pakai angka lama". Knob yang tersedia di `.env`:
> `ATR_SL_MULTIPLIER, MIN_RR, ADX_MIN, BT_SCORE_THRESHOLD, TRAIL_ATR_MULTIPLIER,`
> `ENTRY_MODE, EXIT_MODE, REQUIRE_MTF, BTC_GATE, FIB_CONFLUENCE, TP1_PARTIAL_PCT,`
> `TP1_ATR_MULT, TP2_ATR_MULT, RSI_LOW, RSI_HIGH, ALLOWED_REGIMES`.

### A/B test komponen (apakah benar nambah edge?)
Backtest default sudah meniru bot live (membaca `.env`). Untuk membuktikan tiap
komponen menambah nilai (bukan sekadar noise), pakai CLI flag yang **override
`.env` hanya untuk run itu** (tidak mengubah file):
```powershell
python -m src.ml.backtest --top 100 --tf 1d --limit 2500                # default (= live, dari .env)
python -m src.ml.backtest --top 100 --tf 1d --limit 2500 --no-btc-gate  # tanpa gate BTC
python -m src.ml.backtest --top 100 --tf 1d --limit 2500 --no-fib       # tanpa konfluensi Fibo
python -m src.ml.backtest --top 100 --tf 1d --limit 2500 --tp1-partial 0.5  # uji partial exit
```
> ⚠️ Pada sampel kecil (n<20), beda antar-run sering hanya **noise satu-dua
> coin** — jangan ambil kesimpulan "komponen X bikin cuan" dari situ. Bukti nyata
> tetap dari forward-test live (Tahap 4).

---

## Siklus singkat (hafalkan ini)

```
PC:   evaluate  →  baca verdict
                       │
        ❌ ─────────────┤────────────── ✅/🟡
        │                              │
   sweep (tuning)                 VPS: run (24/7)
        │                              │
        └──── ulang                tunggu beberapa minggu
                                       │
                              VPS: trackrecord
                                       │
                          n≥30 & CI>0? ─── ya → pertimbangkan naik modal
                                       └── belum → sweep di PC → ulang
```

---

## Prinsip yang harus dipegang

1. **PC untuk uji, VPS untuk hidup.** Riset berat di PC; bot ringan jalan di VPS.
2. **Histori menyaring, live membuktikan.** `evaluate` cuma menyaring ide;
   `trackrecord` (hasil nyata) adalah hakim final.
3. **Jangan overtuning.** Kalau ubah parameter terus sampai backtest "bagus",
   itu overfit. Cukup cari yang robust lalu buktikan live.
4. **Bot = alat bantu + disiplin, bukan mesin uang.** Selalu pasang SL, kelola
   ukuran posisi, dan jangan percaya angka backtest sebelum terbukti live.
5. **Eksekusi tetap manual.** Bot kirim sinyal; kamu yang beli/jual di exchange.

---

## Troubleshooting cepat

| Masalah | Sebab umum | Solusi |
|---|---|---|
| Tidak ada sinyal masuk | pasar RISK_OFF (BTC bearish) | normal — bot sengaja diam. Cek `python -m src.main regime` |
| Sinyal tidak ke Telegram | `DRY_RUN=true` atau token salah | set `DRY_RUN=false`, cek token via `test-telegram` |
| `trackrecord` kosong | belum ada posisi closed | tunggu bot jalan & posisi selesai |
| Error koneksi exchange | ISP blokir | sudah pakai mirror; cek internet VPS |
| Mau lihat contoh sinyal | — | `python -m src.main demo-signal` |
