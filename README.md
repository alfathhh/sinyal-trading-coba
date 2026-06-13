# Crypto Spot Signal Bot

Bot sinyal trading **kripto SPOT** (long-only) bergaya **Zeta AI**: mengambil
ratusan coin, menganalisisnya dengan banyak lapisan indikator + konteks pasar +
LLM, lalu mengirim sinyal **BUY / WATCHLIST** ke **Telegram** lengkap dengan
Entry, Take Profit, Stop Loss, dan pelacakan posisi otomatis.

> ⚠️ **Disclaimer.** Ini alat bantu analisis, **bukan ajakan beli/jual**.
> Trading kripto berisiko tinggi. Selalu DYOR dan pasang Stop Loss. Bot tidak
> pernah menempatkan order — eksekusi tetap manual di tangan kamu.

---

## Daftar Isi
1. [Konsep & Filosofi](#1-konsep--filosofi)
2. [Arsitektur](#2-arsitektur)
3. [Instalasi & Setup](#3-instalasi--setup)
4. [Cara Menjalankan](#4-cara-menjalankan)
5. [Definisi Setiap Analisis Teknikal](#5-definisi-setiap-analisis-teknikal)
6. [Sistem Scoring (5 Pilar + Gate)](#6-sistem-scoring-5-pilar--gate)
7. [Market Regime (Filter Makro)](#7-market-regime-filter-makro)
8. [Level: Entry / TP / SL](#8-level-entry--tp--sl)
9. [Cara Membaca Sinyal](#9-cara-membaca-sinyal)
10. [Pelacakan Posisi (Tracking)](#10-pelacakan-posisi-tracking)
11. [Backtest](#11-backtest)
    - [11b. Cara Tuning kalau hasil jelek](#11b-kalau-hasil-backtest-jelek--cara-tuning)
    - [11c. Hasil Riset Iteratif](#11c-hasil-riset-iteratif-backtest--evaluasi--improve)
    - [11d. Validasi Anti-Overfit & Forward Test](#11d-validasi-anti-overfit--forward-test)
    - [11e. Cara Evaluasi Berkala](#11e-cara-evaluasi-berkala-panduan-praktis)
12. [LLM Multi-Provider](#12-llm-multi-provider)
13. [Pertimbangan, Batasan & Bias](#13-pertimbangan-batasan--bias)
14. [Konfigurasi Lengkap](#14-konfigurasi-lengkap)
15. [FAQ](#15-faq)

---

## 1. Konsep & Filosofi

### Spot = hanya bisa LONG
Bot ini khusus **spot** (beli–tunggu–jual). Tidak ada short, tidak ada
leverage. Konsekuensinya menyetir seluruh desain:

- **Tidak ada profit dari pasar turun.** Maka **filter kondisi pasar (regime)
  adalah penentu utama**, bukan pelengkap. Sekitar 80% altcoin bergerak searah
  Bitcoin — membeli alt saat BTC turun = melawan arus.
- **Menahan diri itu strategi.** Saat pasar `RISK_OFF`, **tidak mengirim sinyal
  adalah keputusan yang benar**. Bot nyaman diam berhari/berminggu.
- **Selektif > sering.** Lebih baik 3 sinyal berkualitas seminggu daripada 30
  sinyal biasa. Ini bukan bot "FOMO".

### Prinsip kerja
1. **Multi-timeframe hierarki** — TF besar memberi izin, TF kecil memberi timing.
2. **Scoring multi-pilar + gate** — beberapa kondisi bersifat *deal-breaker*
   (mengalikan skor ke ~0), bukan sekadar menambah.
3. **Jujur soal batasan** — "smart money" di kripto tanpa data on-chain berbayar
   hanyalah *proxy sentimen*, dan kami tidak mengklaim lebih.
4. **Validasi sebelum percaya** — ada backtest engine untuk menguji strategi di
   data historis (anti-lookahead, walk-forward).

---

## 2. Arsitektur

```
                       ┌──────────────────┐
   APScheduler ───────▶│   Orchestrator   │
   scan 4x/hari        └────────┬─────────┘
   tracking 10m                 │
   regime 30m      ┌────────────┼─────────────┐
                   ▼            ▼              ▼
            ┌────────────┐ ┌──────────┐ ┌────────────┐
            │ Data (CCXT)│ │ Analysis │ │  Signals   │
            │ Binance    │▶│ indikator│▶│ scoring    │
            │ mirror +   │ │ regime   │ │ levels     │
            │ Gate.io    │ │ volume   │ │ generator  │
            └────────────┘ │ smartmny │ └─────┬──────┘
                           │ LLM      │       │
                           └──────────┘       ▼
            ┌────────────┐            ┌────────────────┐
            │  Database  │◀──────────▶│  Tracking      │
            │  (SQLite)  │            │  (state machine)│
            └────────────┘            └───────┬────────┘
                                              ▼
                                       ┌────────────┐
                                       │  Telegram  │
                                       └────────────┘
```

### Struktur folder
```
config/settings.py        konfigurasi terpusat (.env)
src/
  data/      exchange, universe, ohlcv, derivatives
  analysis/  indicators, volume, volume_profile, levels_sr,
             regime, smartmoney, correlation, sentiment, onchain(opsional)
             llm/  base, anthropic_client, openai_compat, router, prompts
  signals/   scoring, levels, risk, portfolio, generator
  tracking/  position (state machine), tracker (auditor)
  notify/    formatter (gaya Zeta), telegram
  ml/        backtest (aktif), features & store (stub ML, ditunda)
  db/        models, repo
  orchestrator.py   alur scan/tracking/regime
  main.py           entrypoint + scheduler
```

---

## 3. Instalasi & Setup

### Prasyarat
- Python 3.11+ (diuji di 3.13)
- Koneksi internet ke exchange (lihat catatan jaringan di bawah)

### Langkah
```powershell
# 1. install dependency
pip install -r requirements.txt

# 2. salin konfigurasi
Copy-Item .env.example .env

# 3. edit .env — minimal isi (boleh nanti):
#    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID  (untuk kirim sinyal)
#    salah satu LLM key (opsional, untuk narasi pattern/opinion)
```

### Catatan jaringan (PENTING untuk Indonesia)
Banyak ISP Indonesia memblokir `api.binance.com` dan `fapi.binance.com`. Bot
sudah mengatasinya secara otomatis:
- **Spot**: memakai mirror data publik resmi **`data-api.binance.vision`**
  (endpoint `/api/v3/*` identik, read-only). Diatur via
  `BINANCE_USE_DATA_MIRROR=true`.
- **Derivatif** (funding/OI): memakai **Gate.io** karena Binance futures diblokir.
- **Fallback** exchange: **Gate.io** (`SECONDARY_EXCHANGE=gate`).

Jika jaringanmu tidak memblokir Binance, semuanya tetap bekerja.

### Mendapatkan kredensial Telegram
1. Chat **@BotFather** → `/newbot` → dapatkan **bot token**.
2. Tambahkan bot ke grup/channel, lalu ambil **chat id** (mis. via
   `@userinfobot` atau API `getUpdates`).
3. Isi `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` di `.env`.

---

## 4. Cara Menjalankan

```powershell
# jalankan scheduler 24/7 (scan 4x/hari, tracking 10m, regime 30m)
python -m src.main run

# satu kali scan untuk uji (batasi coin biar cepat)
python -m src.main scan --max-coins 20

# audit posisi terbuka sekali
python -m src.main track

# cek kondisi pasar (regime) sekarang
python -m src.main regime

# uji koneksi Telegram
python -m src.main test-telegram

# evaluasi track record sinyal LIVE (forward test — hakim final)
python -m src.main trackrecord

# backtest satu coin
python -m src.ml.backtest --symbol BTC/USDT --tf 4h --limit 6000
python -m src.ml.backtest --symbol SOL/USDT --tf 4h --walk

# evaluasi data histori (lihat bagian 11e untuk detail)
python -m src.ml.simulate  --top 80 --tf 4h --limit 6000   # edge di sampel besar
python -m src.ml.validate  --top 30 --tf 1d --warmup 120    # uji anti-overfit
python -m src.ml.benchmark --top 20 --tf 1d                 # vs Buy & Hold
python -m src.ml.sweep     --top 8  --tf 4h --quick         # cari parameter robust
```

> **DRY_RUN** (`.env`, default `true`): saat `true`, pesan dicetak ke log dan
> **tidak** benar-benar dikirim ke Telegram. Set `false` untuk produksi.

> 📖 **Referensi lengkap semua perintah & parameter:** lihat [`COMMANDS.md`](COMMANDS.md).
> 🗺️ **Alur kerja lengkap (setup → validasi → deploy → evaluasi):** lihat [`WORKFLOW.md`](WORKFLOW.md).

### Deploy ke VPS (RAM 2GB / 1 core cukup)
Bot produksi ringan dan cocok untuk VPS kecil:
- **RAM:** peak ~300–400MB saat scan (cache OHLCV otomatis dilepas tiap selesai
  scan). Sisa lega di 2GB.
- **CPU:** 1 core cukup — scan hanya 4x/hari dan didominasi menunggu API (I/O),
  indikator sudah O(n).

**Yang boleh jalan di VPS:** `run`, `track`, `regime`, `trackrecord`.
**JANGAN jalankan di VPS** (berat, untuk laptop/PC saja): `simulate --top`,
`sweep`, `backtest --limit` besar, `validate`, `benchmark`.

Jalankan persisten dengan systemd (Linux):
```ini
# /etc/systemd/system/cryptobot.service
[Unit]
Description=Crypto Spot Signal Bot
After=network-online.target

[Service]
WorkingDirectory=/opt/kripto-trading
ExecStart=/usr/bin/python3 -m src.main run
Environment=PYTHONPATH=/opt/kripto-trading
Environment=PYTHONUTF8=1
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl enable --now cryptobot
sudo systemctl status cryptobot
journalctl -u cryptobot -f          # lihat log realtime
```

Tips VPS:
- Pakai swap 1–2GB sebagai jaring pengaman (opsional, jarang terpakai).
- `MIN_QUOTE_VOLUME_USD` lebih tinggi = universe lebih kecil = RAM lebih hemat.
- `LLM_ENABLED=false` bila tak mau biaya/latensi API LLM di VPS.

---

## 5. Definisi Setiap Analisis Teknikal

Bagian ini menjelaskan **konsep**, **cara baca**, dan **pertimbangan** tiap
indikator/analisis yang dipakai bot. Di sinyal, tiap komponen diberi **lampu**:
🟢 bullish/mendukung · 🔴 bearish/hati-hati · 🟡/⚪ netral.

### 5.1 EMA (Exponential Moving Average) 20 / 50 / 200
- **Konsep:** rata-rata harga dengan bobot lebih besar pada data terbaru.
  Dipakai untuk membaca arah & tingkat tren.
- **Cara baca:** harga > EMA20 > EMA50 > EMA200 = struktur tren naik kuat
  (*EMA stack* bullish). Susunan terbalik = tren turun.
- **Pertimbangan:** EMA itu *lagging* (telat). Bagus untuk konfirmasi tren,
  buruk untuk titik balik. EMA200 dipakai sebagai garis batas bull/bear makro.

### 5.2 RSI (Relative Strength Index, 14)
- **Konsep:** osilator momentum 0–100 yang mengukur kecepatan & besar perubahan
  harga.
- **Cara baca:** >70 overbought (mahal/rawan koreksi), <30 oversold
  (murah/rawan bounce), ~50 netral.
- **Pertimbangan penting:** **RSI dibaca per-konteks regime.** Oversold di
  *uptrend* = peluang beli (dip buy); oversold di *downtrend* = "pisau jatuh"
  (bahaya). Bot menyesuaikan interpretasi ini otomatis (lihat pilar Momentum).

### 5.3 MACD (Moving Average Convergence Divergence)
- **Konsep:** selisih EMA12 − EMA26 (garis MACD), garis sinyal = EMA9 dari MACD,
  dan *histogram* = MACD − sinyal.
- **Cara baca:** MACD > sinyal & histogram positif = momentum naik. Histogram
  membesar = momentum menguat.
- **Pertimbangan:** bagus untuk momentum & persilangan, tapi banyak sinyal palsu
  di pasar sideways.

### 5.4 ADX (Average Directional Index, 14)
- **Konsep:** mengukur **kekuatan tren** (bukan arahnya), skala 0–100.
- **Cara baca:** >25 = tren kuat (layak diikuti), <20 = sideways/lemah.
- **Pertimbangan:** ADX tinggi tanpa konteks arah tidak berarti naik — harus
  dipadukan EMA/MACD untuk tahu arah.

### 5.5 ATR (Average True Range, 14)
- **Konsep:** rata-rata rentang gerak harga = ukuran **volatilitas**.
- **Cara baca:** ATR tinggi = coin bergerak liar; rendah = tenang.
- **Pemakaian:** **dasar Stop Loss adaptif.** SL default = harga − 1.5 × ATR.
  Ini lebih masuk akal daripada SL persen flat karena menyesuaikan karakter tiap
  coin. Coin dengan ATR 8%/hari tidak boleh dipasang SL -3% (langsung ketendang
  oleh noise biasa).

### 5.6 VWAP (Volume Weighted Average Price)
- **Konsep:** harga rata-rata tertimbang volume = "harga wajar".
- **Cara baca:** harga < VWAP = relatif murah; harga > VWAP = relatif mahal.
- **Pertimbangan:** versi di bot adalah *rolling VWAP* (proxy), bukan VWAP harian
  reset. Cukup untuk konteks posisi harga jangka pendek.

### 5.7 RVOL (Relative Volume)
- **Konsep:** volume saat ini dibanding rata-rata 20 periode.
- **Cara baca:** RVOL > 1.5–2 = ada lonjakan perhatian → breakout lebih
  meyakinkan. RVOL < 1 = sepi.
- **Pertimbangan:** breakout **tanpa volume sering fakeout.** RVOL adalah
  penyaring kualitas breakout.

### 5.8 OBV (On-Balance Volume)
- **Konsep:** akumulasi volume berarah (volume ditambah saat naik, dikurang saat
  turun). Trennya mengonfirmasi/mendivergensi harga.
- **Cara baca:** OBV naik bareng harga = tren sehat. OBV naik saat harga datar =
  akumulasi diam-diam (bullish).

### 5.9 CVD (Cumulative Volume Delta) — proxy
- **Konsep:** akumulasi selisih tekanan beli vs jual.
- **Catatan kejujuran:** OHLCV tidak memberi sisi *aggressor* sebenarnya, jadi
  bot memakai **proxy** berbasis posisi *close* dalam rentang candle (close dekat
  high = tekanan beli). Ini aproksimasi, bukan CVD order-flow sejati.
- **Cara baca:** CVD naik = tekanan beli dominan; **divergence** (harga turun,
  CVD naik) = sinyal akumulasi yang menarik.

### 5.10 Volume Profile (POC, Value Area)
- **Konsep:** distribusi volume **per level harga** (bukan per waktu).
  - **POC (Point of Control):** harga dengan volume terbanyak = magnet harga &
    S/R kuat.
  - **Value Area (VAL–VAH):** rentang ~70% volume = zona "harga wajar".
- **Cara baca:** harga di bawah VAL = murah secara distribusi; di atas VAH =
  mahal. POC sering jadi target/penahan.
- **Catatan:** karena tanpa data per-tick, volume tiap candle disebar merata
  pada rentang low–high (aproksimasi yang memadai untuk S/R).

### 5.11 Support / Resistance (Swing & Prev D/W)
- **Konsep:** level harga tempat tekanan beli (support) atau jual (resistance)
  historis menumpuk.
- **Sumber:** swing high/low (fractal), high/low hari & minggu sebelumnya, POC.
- **Pemakaian:** Entry dekat support, TP1 di resistance terdekat, SL di bawah
  swing low struktural.

### 5.12 Fibonacci (Retracement + Extension)
- **Konsep:** rasio Fibonacci pada satu *leg* tren (swing low → swing high).
  - **Retracement** (0.382 / 0.5 / 0.618 / 0.786): seberapa dalam harga
    *pullback* sebelum lanjut. **Golden Pocket (0.5–0.618)** = zona dip-buy yang
    paling dihormati analis.
  - **Extension** (1.272 / 1.618 / 2.0 / 2.618): proyeksi target di atas swing
    high.
- **Pemakaian di bot:**
  - **Display:** sinyal Telegram menampilkan Golden Pocket (zona dip) & ekstensi
    1.618 sebagai konteks.
  - **TP2:** ekstensi 1.618 jadi kandidat TP2 (hanya saat momentum kuat).
  - **Konfluensi (opsional, `FIB_CONFLUENCE`):** bila harga berada di Golden
    Pocket, pilar *location* mendapat **boost kecil (+0.15)**. Fibo diperlakukan
    sebagai **penguat (konfirmasi), bukan pemicu mandiri** — sesuai praktik
    analis: Fibo paling kuat saat bertepatan dengan S/R/EMA/POC.
- **Catatan jujur:** boost ini selaras antara live & backtest (lewat saklar
  `--no-fib` untuk A/B test). Pada uji awal (Daily, n kecil) Fibo **tidak
  merusak** hasil tapi **belum terbukti menambah edge** — beda tipisnya masih
  noise sampel kecil. Bukti nyata menunggu forward-test.

### 5.13 Smart Money Flow (pengganti "Bandarmologi")
Kripto tidak punya data broker/asing seperti saham. Sebagai gantinya bot memakai
**proxy sentimen & flow** (semua gratis):
- **Order Book Imbalance:** rasio tekanan beli vs jual di buku order
  `(bid − ask)/(bid + ask)` dalam ±0.5% dari mid-price.
  - ⚠️ **Mudah dimanipulasi (spoofing).** Diperlakukan sebagai *konfirmasi
    lemah*, bobotnya diredam.
- **Funding Rate** (futures): sangat positif = long *crowded* →
  **kontra-indikator** (rawan long-squeeze). Negatif = potensi short-squeeze.
- **Open Interest:** OI naik + harga naik = uang baru masuk (sehat).
- **Catatan kejujuran:** ini **bukan** jejak whale sungguhan. Tanpa data on-chain
  berbayar (lihat modul opsional `onchain.py`), ini hanya proxy, maka **bobotnya
  paling kecil** di antara pilar.

### 5.14 Fear & Greed Index
- **Konsep:** indeks sentimen pasar 0–100 (sumber: alternative.me).
- **Cara baca:** <25 *Extreme Fear* (historis sering dekat bottom — peluang
  kontrarian), >75 *Extreme Greed* (rawan koreksi).

### 5.15 Korelasi & Sektor
- **Konsep:** mencegah watchlist redundan. Mengirim 8 coin berkorelasi ~0.9 itu
  **satu taruhan**, bukan diversifikasi.
- **Pemakaian:** kandidat yang korelasi return hariannya ≥ 0.85 dengan coin yang
  sudah dipilih akan **di-skip**. Coin juga ditag per sektor (L1/L2/DeFi/AI/meme/
  RWA/dll) untuk konteks rotasi.

---

## 6. Sistem Scoring (5 Pilar + Gate)

Bot **tidak** sekadar "menghitung lampu hijau". Internalnya memakai sistem
terukur, lampu hanya untuk tampilan (hybrid).

### Langkah 1 — Skor kontinu per indikator `[-1, +1]`
Tiap indikator dinormalisasi ke skor, bukan biner. RSI dimaknai per-regime.

### Langkah 2 — 5 Pilar independen (anti double-counting)
Indikator dikelompokkan supaya momentum tidak dihitung berkali-kali:

| Pilar | Isi | Bobot default |
|---|---|---|
| **Trend** | EMA stack, ADX, struktur MTF | 25% |
| **Momentum** | MACD, RSI (kontekstual regime) | 20% |
| **Volume** | RVOL, OBV, CVD | 20% |
| **Location** | posisi vs S/R, VWAP, Value Area, Fibo golden pocket | 20% |
| **Smart Money** | order book, funding, OI | 15% |

Bobot dapat diubah di `.env` (`WEIGHT_*`) dan idealnya disetel via backtest.

### Langkah 3 — Gate multiplikatif (deal-breaker)
Beberapa kondisi **mengalikan** skor (bisa → ~0), bukan menambah:

```
skor_akhir = skor_pilar × regime_gate × mtf_gate × liquidity_gate
```
- `regime_gate`: pengali dari kondisi pasar (RISK_OFF → ×0.2).
- `mtf_gate`: ×1.0 jika timeframe selaras, ×0.7 jika tidak.
- `liquidity_gate`: ×0 jika spread terlalu lebar.

Hasil dipetakan ke **0–100**. Ini meniru cara trader nyata: satu *deal-breaker*
membatalkan semua kelebihan lain.

### Ambang keputusan
- `score ≥ SCORE_THRESHOLD_BUY` (default 75) **dan** harga dekat support → **BUY**
- `score ≥ SCORE_THRESHOLD_WATCH` (default 60) → **WATCHLIST**
- di bawah itu → **skip** (tidak dikirim)

> Dengan ambang produksi 75/60 dan filosofi selektif, **banyak scan tidak
> menghasilkan sinyal**. Itu disengaja.

---

## 7. Market Regime (Filter Makro)

Lapisan **paling penting** untuk spot. Menilai kondisi BTC + sentimen, lalu
menentukan boleh-tidaknya mencari sinyal beli alt.

### 5 State
| State | Arti | Efek |
|---|---|---|
| 🟢 **RISK_ON** | BTC bull sehat | sinyal alt normal (×1.0–1.1) |
| 🟢 **BTC_BULL** | BTC kuat, alt belum tentu | alt diperketat (×0.8) |
| 🟡 **RANGING** | sideways, ADX rendah | hanya skor sangat tinggi (×0.6) |
| 🔴 **RISK_OFF** | BTC bearish | **stop sinyal BUY** (×0.2) |
| 🔴 **HIGH_VOL** | volatilitas/ketakutan ekstrem | skip hampir semua (×0.15) |

### Structure Break
Bila BTC menembus swing-low kunci + di bawah EMA200, bot mendeteksi
**structure break** → membekukan sinyal baru dan **mengetatkan trailing** posisi
terbuka pada audit berikutnya. Momen transisi bull→bear adalah saat paling
berbahaya, dan ini menanganinya.

### Input
BTC/USDT (1D + 4H), EMA50/200, ADX, ATR%, swing low, dan Fear & Greed Index.

### Override gate (opsional, RISIKO TINGGI)
Default `OVERRIDE_REGIME_GATE=false`: saat RISK_OFF/HIGH_VOL bot **diam** (kirim
no-trade report). Ini perilaku aman & disarankan.

Bila kamu **tetap mau lihat & ambil peluang** walau pasar bahaya, set
`OVERRIDE_REGIME_GATE=true`. Efeknya:
- Bot **tetap analisis & kirim sinyal** walau regime tidak aman.
- Tiap sinyal diberi **banner warning mencolok** (🚨 SINYAL LAWAN ARAH PASAR).
- Jumlah sinyal dibatasi lebih ketat (`OVERRIDE_MAX_SIGNALS`, default 3).
- Scan dicatat dengan note `danger-override`.

> ⚠️ Ini melawan tren BTC — ~80% alt cenderung ikut turun saat BTC lemah.
> Hanya untuk yang paham risiko: kecilkan size, SL ketat, siap salah. Bot hanya
> memberi info + peringatan; **keputusan & risiko ada di tanganmu.**

---

## 8. Level: Entry / TP / SL

### Entry
- **BUY:** harga saat ini bila sudah dekat support.
- **WATCHLIST:** sedikit di atas support (pasang BUY LIMIT, tunggu pullback).

### Stop Loss — urutan logika
1. **Struktural dulu:** di bawah swing low / support terdekat (di situ tesis
   "tren naik" batal).
2. **Bandingkan ATR:** kandidat = harga − 1.5 × ATR.
3. **Ambil yang lebih masuk akal**; jika SL terlalu jauh sehingga R:R < minimum
   → **sinyal dibuang** (tidak dipaksakan).

Sinyal menyediakan **3 opsi SL** (kamu pilih sesuai profil risiko):
- **Default (ATR):** mengikuti volatilitas — performa terbaik untuk yang sabar.
- **Moderat (−5%):** keseimbangan.
- **Konservatif (−3%):** proteksi maksimal, tapi lebih sering kena.

### Take Profit
- **TP1:** resistance struktural terdekat (target realistis).
- **TP2 (Fibo 1.618):** target agresif — **hanya** muncul saat momentum kuat
  (ADX tinggi + volume mendukung).

### Risk/Reward
`R:R = (TP1 − Entry) / (Entry − SL_default)`. Sinyal **wajib R:R ≥ 1.5**
(`MIN_RR`), idealnya ≥ 2. Dihitung **sebelum** sinyal lolos.

---

## 9. Cara Membaca Sinyal

Contoh pesan dan cara membacanya:

```
🪙 CRYPTO SPOT SIGNAL 🪙

Coin: INJ/USDT
Signal: 🟢 BUY  |  Score: 82/100
🧭 Regime: 🟢 RISK_ON

💵 Entry: $2.4500
🎯 TP1: $2.6800 (+9.4%)
🎯 TP2 (Fibo 1.618): $2.9500 (+20.4%)
🛡️ Stop Loss:
  → Default (ATR): $2.3000 (-6.1%)
  → Moderat (-5%): $2.3275
  → Konservatif (-3%): $2.3765
⚖️ Risk/Reward: 1 : 2.10

📊 Technical Conclusion:
- MACD / RSI / EMA / VWAP / ADX / ATR (+ lampu 🟢🟡🔴)
📈 Volume: RVOL 2.4x | OBV ↑ | CVD + 🟢
🏦 Smart Money Flow: 🟢🟢 STRONG_BUY
😨 Fear & Greed: 52
👁️ Pattern Analyst: (narasi LLM)
💡 Analyst Opinion: (narasi LLM)
📊 Backtest setup ini: WR 64% | PF 1.9 | n=210
🔗 Chart TradingView
```

### Header
- 🟢 **BUY** = sinyal beli, harga sudah di area entry. Bisa langsung pasang.
- 👀 **WATCHLIST** = bagus tapi tunggu pullback. Pasang **BUY LIMIT** di Entry.
  **Batal** jika support tembus / BTC breakdown.

### Langkah eksekusi (manual di broker/exchange kamu)
1. Cek **Entry, TP1, TP2 (jika ada)**, dan pilih **SL** sesuai profil risiko.
2. Pasang **BUY LIMIT** di harga Entry.
3. Pasang **SELL LIMIT** di TP1 (atau TP2 jika agresif).
4. **WAJIB pasang Stop Loss** — pilih Default/Moderat/Konservatif.
5. Terima notifikasi tracking dari bot → biarkan sistem memantau.

### Membaca lampu
🟢 mendukung naik · 🔴 hati-hati · 🟡/⚪ netral. Semakin banyak 🟢, semakin kuat.
Kamu tidak perlu hafal semua indikator — lihat saja **Score** + dominasi warna.

### Score
- 75–100: setup kuat
- 60–74: layak pantau (umumnya WATCHLIST)
- < 60: tidak dikirim

---

## 10. Pelacakan Posisi (Tracking)

Auditor berjalan tiap **10 menit** untuk tiap posisi BUY. State machine:

```
OPEN ──harga≥TP1──▶ TP1_HIT   (SL dikunci di TP1 = lock profit) 🏆
TP1_HIT ──harga naik──▶ trailing stop naik mengikuti peak (peak − 4.5×ATR)
TP1_HIT ──naik tiap +5%──▶ MILESTONE (notif "profit terus naik") 📈
TP1_HIT ──harga jatuh ke trailing stop──▶ CLOSED_LOCK (profit terkunci) 🔒
OPEN ──harga≤SL──▶ CLOSED_SL (stop loss) 🛑
TP1_HIT ──harga≥TP2──▶ CLOSED_TP (target penuh)
```

Setelah **TP1 hit**, posisi menjadi *guaranteed profit*: SL minimal terkunci di
TP1. Lalu **trailing stop berbasis ATR** mengikuti harga (peak − `TRAIL_ATR_MULTIPLIER`
×ATR, default 4.5) — ini **membiarkan profit berjalan** menangkap tren besar,
bukan exit cepat di TP1. Riset membuktikan trailing lebar inilah yang membalik
strategi dari rugi menjadi profit (lihat 11c). Saat **BTC structure break**,
trailing semua posisi diketatkan otomatis.

---

## 11. Backtest

Mesin validasi strategi (**bukan ML**) untuk menguji apakah logika entry
profitable di data historis.

```powershell
# satu coin (data maksimal ~2.7 tahun, hasil otomatis disimpan)
python -m src.ml.backtest --symbol BTC/USDT --tf 4h --limit 6000

# walk-forward (out-of-sample bergeser)
python -m src.ml.backtest --symbol SOL/USDT --tf 4h --walk

# banyak coin sekaligus (N teratas dari universe) + ranking agregat
python -m src.ml.backtest --top 10 --tf 4h --limit 6000

# tanpa menyimpan hasil
python -m src.ml.backtest --symbol BTC/USDT --no-save
```

> Catatan performa: backtest menghitung ulang indikator pada window yang membesar
> (O(n²)). Untuk `--top` banyak coin dengan `--limit` besar, prosesnya bisa
> beberapa menit. Kecilkan `--limit` (mis. 2000) untuk uji cepat.

### Anti-bias (penting agar hasil jujur)
- **No lookahead:** indikator pada bar *t* hanya pakai data ≤ *t*.
- **Next-bar fill:** entry/exit di bar berikutnya (open), bukan bar sinyal.
- **Fee + slippage:** dipotong (0.1% fee/sisi + 0.05% slippage).
- **Intrabar konservatif:** jika satu bar menyentuh TP & SL, **SL didahulukan**.
- **BTC macro gate:** backtest memakai gate makro BTC yang sama seperti live —
  entry **ditolak saat BTC bear/structure-break** (no-lookahead, pakai bar harian
  BTC yang sudah closed). Ini membuat angka backtest mencerminkan bot live yang
  sebenarnya, bukan best-case. Default **aktif**; matikan dengan `--no-btc-gate`
  untuk menguji apakah alt punya edge independen dari BTC (mis. alt season).
- **Fibonacci konfluensi:** boost golden pocket diterapkan IDENTIK di live &
  backtest (saklar `--no-fib`), jadi A/B test-nya jujur — bukan membandingkan dua
  logika berbeda.
- **Walk-forward:** data dibagi beberapa fold berurutan (out-of-sample bergeser)
  untuk menghindari curve-fitting.

### Output (informatif)
Tiap backtest mencetak laporan lengkap:
- **Metrik utama:** Win Rate, Profit Factor, Expectancy, Avg Win/Loss, Total
  Return, Max Drawdown, jumlah trade (*n*), rata-rata holding.
- **Breakdown exit:** berapa kali keluar di TP2 / TP1 / SL + rata-rata hasilnya.
- **Per-regime:** performa dipecah per kondisi coin saat entry (BULL_TREND /
  BULL_WEAK / RANGING / BEAR / HIGH_VOL) — ini "emas": tahu strategi profit di
  kondisi apa.
- **Verdict:** penilaian cepat ✅ LAYAK / 🟡 MARGINAL / ❌ TIDAK LAYAK /
  ⚠️ SAMPEL KECIL (n < 20 belum signifikan).

Contoh:
```
========================================================
  BACKTEST SOL/USDT 4h  [single]
========================================================
  Periode      : 2023-11-02 -> 2026-04-18
  Jumlah trade : 13
  Win rate     : 46.2%
  Profit factor: 1.65
  Expectancy   : 1.03% / trade
  Total return : 12.3%
  Max drawdown : -10.6%

  Breakdown exit:
    TP2 :   1x (7.7%)   avg +14.77%
    TP1 :   5x (38.5%)  avg +3.86%
    SL  :   7x (53.8%)  avg -2.94%

  Per-regime (kondisi coin saat entry):
    BULL_TREND  : n=  9  WR=33.3%  PF=1.3   exp=+0.62%
    BULL_WEAK   : n=  2  WR=100%   PF=999   exp=+3.20%
    RANGING     : n=  2  WR=50%    PF=1.78  exp=+0.76%

  Verdict: ⚠️ SAMPEL KECIL — belum signifikan (butuh n>=20)
========================================================
```

### Penyimpanan hasil
Setiap run otomatis disimpan ke 3 tempat (kecuali `--no-save`):
- **JSON** lengkap: `reports/backtest/<symbol>_<tf>_<timestamp>.json`
- **CSV** ringkasan (append): `reports/backtest/summary.csv` — untuk membandingkan
  antar waktu/parameter.
- **Database**: tabel `backtest_runs` (`metrics_json` menyimpan detail penuh).

> Backtest bisa menunjukkan strategi **rugi** — itu fungsinya. Lebih baik tahu
> dari data historis daripada dari uang nyata.

### Kapan dijalankan?
Backtest **tidak terjadwal** (manual/on-demand). Jalankan:
- **sekarang, sebelum produksi** (validasi awal — ini langkah pertama yang benar),
- setiap kali mengubah parameter (bobot, threshold, ATR multiplier),
- berkala (mis. bulanan) untuk cek relevansi dengan kondisi pasar terbaru.

---

## 11b. Kalau Hasil Backtest Jelek — Cara Tuning

Jangan asal ubah angka. Ikuti urutan diagnosis ini.

### Langkah 0 — Pahami KENAPA jelek (baca breakdown)
Output backtest sudah memberi petunjuk:
- **Win rate rendah TAPI avg_win ≫ avg_loss** → strategi sebenarnya sehat, cuma
  butuh lebih banyak sampel. Jangan diutak-atik.
- **Banyak SL beruntun** → SL terlalu ketat, kena noise. Naikkan `--atr-mult`.
- **TP1 sering hampir kena lalu balik** → TP1 terlalu jauh. (resistance terlalu
  optimis / turunkan target).
- **Per-regime: profit di BULL_TREND, rugi di RANGING/BEAR** → ini paling sering.
  Solusinya **bukan** ubah indikator, tapi **batasi regime** (`--regimes`).

### Parameter yang bisa di-tuning (urut dari dampak terbesar)
Semua bisa diuji lewat flag CLI `backtest` atau dicari otomatis oleh `sweep`.

| Parameter | Flag | Default | Kapan diubah |
|---|---|---|---|
| Regime yang diizinkan | `--regimes` | BULL_TREND,BULL_WEAK,RANGING | rugi di regime tertentu → buang |
| Stop Loss (×ATR) | `--atr-mult` | 2.0 | sering kena SL lalu naik → 2.0–2.5 |
| R:R minimum | `--min-rr` | 1.5 | mau lebih selektif → 2.0 |
| Ambang skor pilar | `--score-th` | 0.10 | terlalu banyak sinyal lemah → naikkan |
| ADX minimum | `--adx-min` | 20 | mau hanya tren kuat → 25 |
| Window RSI | `--rsi-low/--rsi-high` | 40/72 | hindari beli overbought |
| BTC macro gate | `--no-btc-gate` | aktif | matikan untuk uji edge alt independen (alt season) |
| Konfluensi Fibonacci | `--no-fib` | aktif | matikan untuk A/B test kontribusi golden pocket |
| Konfirmasi MTF | `--no-mtf` | aktif | matikan untuk lebih banyak sinyal |

Contoh menguji satu perubahan:
```powershell
# beri ruang SL lebih lebar + hanya tren kuat + hanya regime bull
python -m src.ml.backtest --symbol SOL/USDT --tf 4h --limit 6000 ^
    --atr-mult 2.5 --adx-min 25 --regimes BULL_TREND,BULL_WEAK
```

### Aturan emas anti-overfit
> Ubah **satu** parameter → backtest ulang → cek apakah membaik di
> **walk-forward** (semua fold), bukan cuma satu periode. Membaik di 1 fold tapi
> jeblok di fold lain = overfit, batalkan.

Jangan kejar PF 5.0 di satu coin (pasti curve-fitting). Target realistis:
**PF 1.3–1.8 yang KONSISTEN** lintas coin & fold.

### Parameter Sweep (otomatis cari yang robust)
Daripada coba manual satu-satu, `sweep` menguji **grid** parameter pada banyak
coin dengan walk-forward, lalu memberi ranking berdasar **robustness**
(konsisten lintas fold & coin, bukan kebetulan tinggi sekali).

```powershell
# grid kecil, cepat
python -m src.ml.sweep --top 8 --tf 4h --limit 4000 --quick

# grid penuh, simbol manual
python -m src.ml.sweep --symbols "BTC/USDT,ETH/USDT,SOL/USDT" --tf 4h --limit 6000
```

Output: tabel TOP 10 kombinasi + rekomendasi terbaik. Metrik kunci:
- **robust**: skor gabungan (makin tinggi makin baik; negatif = rugi).
- **consistency**: proporsi fold yang profitable (PF>1). Terapkan **hanya** bila
  `consistency ≥ 0.6`.
- **mean_pf / total_n**: rata-rata profit factor & jumlah trade.

Hasil disimpan di `reports/sweep/`. Setelah dapat kombinasi robust, terapkan ke
`.env` (`ATR_SL_MULTIPLIER`, `MIN_RR`, dll) dan/atau jadikan default config.

> ⚠️ **Realita jujur:** mungkin saja **tidak ada** kombinasi yang profitable di
> periode/coin tertentu (semua robust negatif). Itu bukan kegagalan tool — itu
> kebenaran yang menyelamatkan modalmu. Artinya: strategi entry ini belum punya
> edge di kondisi tsb., jangan dipaksakan ke produksi. Pertimbangkan ganti
> timeframe, perketat regime, atau tunggu kondisi pasar yang lebih sesuai.

---

## 11c. Hasil Riset Iteratif (Backtest → Evaluasi → Improve)

Bagian ini mendokumentasikan proses tuning nyata yang dilakukan: backtest banyak
coin, evaluasi, perbaiki, ulangi. Tujuannya transparansi — supaya kamu tahu
strategi default datang dari mana dan **apa batasannya**.

> **Arah strategi: SWING, bukan day trading.** Riset menunjukkan edge ada di
> timeframe tinggi (Daily/4H) dengan menahan posisi mengikuti tren — BUKAN
> scalping intraday. Day trading spot long-only adalah medan tersulit: fee +
> spread menggerus tiap transaksi, timeframe rendah penuh noise, dan eksekusi
> via notifikasi Telegram terlalu lambat untuk gerakan menit-an. Karena itu
> timeframe live diset ke swing (trigger 4H, konfirmasi Daily/Weekly).

> **Benchmark vs Buy & Hold (penting).** Di window data yang didominasi bull
> market, strategi aktif **kalah** dari sekadar HODL — itu wajar dan universal,
> bukan kegagalan bot. Keunggulan struktural bot ada di **proteksi saat BEAR**
> (regime gate menarik ke cash saat BTC < EMA200), yang tidak terlihat bila
> hanya menguji periode naik. Nilai bot: timing entry + disiplin exit, bukan
> mengalahkan HODL di bull. Ukur dengan metrik risk-adjusted, bukan return
> absolut.

### Ringkasan iterasi
| Iterasi | Perubahan | Hasil (multi-coin) |
|---|---|---|
| Baseline | breakout entry, exit fixed, SL ketat | PF 0.75, WR 20.6% (rugi) |
| 1 | tuning SL & regime | marginal — ATR mult hampir tak berefek |
| 2 | **entry pullback** (beli dip, bukan kejar breakout) | PF naik ke ~0.9 |
| 3 | **exit trailing** (kunci TP1 lalu trail ATR) | PF lewati 1.0 (let winners run) |
| 4 | **timeframe Daily** + finetune ADX/RSI | **PF 1.7–2.0**, konsistensi 0.5 |

### Apa yang dipelajari (insight nyata)
1. **Beli dip > kejar breakout.** Membeli kekuatan (harga sudah jauh di atas
   EMA) cenderung entry dekat puncak lokal → kena chop. Membeli *pullback* ke
   EMA20 dalam uptrend jauh lebih baik.
2. **Biarkan profit berjalan.** Exit kaku di TP1 memotong pemenang. Trailing
   stop (kunci di TP1, lalu ikuti harga dengan jarak ATR) menangkap *fat tail*
   tren — ini yang membalik strategi dari rugi jadi profit.
3. **Daily > 4H** untuk swing spot: lebih sedikit noise, tren berjalan lebih
   jauh, avg_win membesar (+12% vs avg_loss -1.8%).
4. **Regime tetap penentu:** semua entry hanya di BULL_TREND/BULL_WEAK/RANGING.

### Config default baru (`BacktestConfig`)
```
entry_mode = "pullback"     # beli dip dalam uptrend
exit_mode  = "trail"        # kunci TP1, trailing 4.5×ATR
adx_min    = 18             # tren cukup kuat
rsi_max    = 50 (pullback)  # masuk saat RSI cooling
rebound    = wajib          # candle hijau (close>open) = tanda dip mantul,
                            #   bukan pisau jatuh. Sama persis di live & backtest.
btc_gate   = True           # tolak entry saat BTC bear (selaras live)
atr_sl_mult= 2.0            # SL awal
timeframe terbaik: Daily (1d)
```

### ⚠️ Batasan jujur (WAJIB dibaca)
Hasil ini **bukan holy grail**. Dari evaluasi per-coin pada config terbaik:
- Profit **terkonsentrasi di major** (BTC +30%, ETH/TRX/BNB positif). Hanya
  **4 dari 10 coin** yang profitable.
- Banyak altcoin punya **n=1–2 trade** (sampel terlalu kecil, belum signifikan).
- Ada **fragility**: mengubah `rsi_max` dari 50 → 52 menjatuhkan PF dari ~1.9 ke
  ~0.7. Parameter yang sensitif begini = risiko overfitting.

**Kesimpulan praktis:** strategi ini punya edge nyata pada **coin major di
kondisi trending (Daily)**, tapi **belum terbukti robust** untuk seluruh
universe. Rekomendasi:
- Fokuskan ke coin likuid/major dulu.
- Jangan naikkan ukuran posisi berdasarkan backtest ini saja.
- Lanjut kumpulkan data **live** (paper/DRY_RUN) sebelum percaya penuh.
- Re-backtest berkala; bila pasar berubah regime, hasil bisa berbeda.

> Ini contoh kenapa proses "backtest → evaluasi jujur" penting: kita menemukan
> perbaikan nyata (rugi → profit) **sekaligus** batasannya, bukan menipu diri
> dengan satu angka PF yang bagus.

---

## 11d. Validasi Anti-Overfit & Forward Test

Setelah punya kandidat strategi, **berhenti tuning** dan masuk ke validasi. Tuning
lebih jauh = mencocokkan strategi ke noise masa lalu (overfit). Yang benar:
buktikan edge bertahan di data yang **tidak dipakai saat memilih parameter**.

### Simulasi/training di data histori (`src/ml/simulate.py`)
Menggabungkan trade dari BANYAK coin jadi satu pool besar untuk mengatasi masalah
sampel kecil, lalu evaluasi statistik (bootstrap CI, per-regime).
```powershell
# satu sesi atas universe besar (maksimalkan jumlah trade)
python -m src.ml.simulate --top 80 --tf 4h --limit 6000 --warmup 210

# run berkelanjutan (ulang berkala, refresh data tiap iterasi)
python -m src.ml.simulate --top 80 --tf 4h --loop --every 3600
```
Hasil tiap sesi disimpan ke `reports/sim/` (JSON) + DB.

> **Temuan penting (jujur):** memperbesar sampel MEMBONGKAR edge palsu.
> Pada Daily n=33 → PF 2.0 (terlihat bagus), tapi di 4h n=244 → PF 0.74,
> expectancy -0.26%, CI95 [-0.56%, +0.08%] (memeluk nol). **PF tinggi pada
> sampel kecil adalah ilusi.** Kesimpulan apa adanya: strategi default belum
> punya edge yang terbukti signifikan di data histori saat sampel cukup besar.
> Ini bukan kegagalan — ini disiplin statistik yang mencegah kita menipu diri.
>
> Catatan: data histori bersifat statis, jadi "run terus-terusan" tidak
> menambah informasi baru dari periode yang sama. Bukti baru hanya datang dari
> **forward test** (data live yang belum pernah ada) — lihat `trackrecord`.

### Tiga uji statistik (`src/ml/validate.py`)
```powershell
python -m src.ml.validate --top 30 --tf 1d --limit 2500 --warmup 120
```
1. **Coin-split** — pilih config terbaik di set coin *train*, uji di set coin
   *test* yang disjoint. Edge hilang di test = overfit.
2. **Out-of-time holdout** — banding periode awal (in-sample) vs periode akhir
   (holdout). Edge hilang di periode baru = overfit waktu / regime shift.
3. **Bootstrap CI 95%** — apakah expectancy **signifikan > 0** (CI bawah > 0),
   atau cuma hoki beberapa trade (CI melewati 0)?

**Aturan:** pakai config HANYA jika ketiga uji tidak ❌.

### Hasil validasi strategi saat ini (jujur)
- Coin-split: ✅ edge bertahan di coin baru.
- Out-of-time: 🟡 melemah di periode terbaru.
- Bootstrap: 🟡 **CI melewati 0 → belum signifikan secara statistik.**

**Akar masalah: sampel terlalu kecil** (n=20–30 trade). Daily TF pada coin yang
banyak baru listing 2023+ menghasilkan sedikit trade. Bukan parameternya salah —
**datanya belum cukup untuk yakin.** Tuning tidak akan memperbaiki ini; hanya
**lebih banyak data** yang bisa.

### Forward test = penambah data anti-overfit (`trackrecord`)
Satu-satunya data out-of-sample yang **mustahil di-overfit** adalah hasil **live
nyata**. Bot menyimpan tiap sinyal & posisi ke DB. Setelah berjalan (DRY_RUN/
produksi), evaluasi track record real:
```powershell
python -m src.main trackrecord
```
Menampilkan WR / Profit Factor / Expectancy + bootstrap CI dari posisi yang
benar-benar closed, dengan verdict:
- ⚠️ `n<30` → kumpulkan lebih banyak
- ✅ CI bawah > 0 → edge terbukti live
- 🟡 CI melewati 0 → lanjut kumpulkan data

### Checklist menuju "memuaskan" (anti-overfit)
1. ✅ Strategi punya logika ekonomis jelas (beli dip uptrend + trail) — **sudah**.
2. ✅ Parameter sedikit & tidak ekstrem — **sudah** (hindari over-fit knobs).
3. ✅ Lolos coin-split & out-of-time tanpa ❌ — **uji rutin**.
4. ⏳ Bootstrap CI bawah > 0 — **butuh sampel lebih besar**.
5. ⏳ Track record live (n≥30–50) konsisten dengan backtest — **forward test**.
6. ✅ Ekspektasi benar: bot = disiplin + proteksi bear, **bukan** pengalah HODL.

> **Kesimpulan jujur:** belum ada bukti statistik kuat untuk klaim "pasti cuan".
> Yang ada: kerangka kerja yang benar + proses validasi yang jujur. Jalan menuju
> "memuaskan" adalah **mengumpulkan data live (forward test)**, bukan menambah
> tuning. Disiplin ini justru yang menyelamatkan modal dari overfit.

---

## 11e. Cara Evaluasi Berkala (panduan praktis)

Ada **2 jalur evaluasi** dengan tujuan berbeda. Jangan tertukar.

### Jalur 1 — Evaluasi data LIVE (paling penting, hakim final)
Bukti nyata yang **tak bisa di-overfit** — hasil dari sinyal yang benar-benar
dikirim bot seiring waktu.

```powershell
# 1. jalankan bot agar mengumpulkan sinyal (DRY_RUN aman, tidak kirim Telegram)
python -m src.main run

# 2. (tunggu — biarkan posisi terealisasi: TP/SL tercapai)

# 3. evaluasi track record nyata
python -m src.main trackrecord
```

Output: WR / Profit Factor / Expectancy + bootstrap CI95 dari posisi yang sudah
closed, dengan verdict otomatis:
- ⚠️ `n<30` → kumpulkan lebih banyak data
- ✅ CI bawah > 0 → **edge terbukti live**
- 🟡 CI melewati 0 → lanjut kumpulkan data
- ❌ CI atas < 0 → rugi signifikan, evaluasi ulang

**Kapan dijalankan:** tiap beberapa minggu, atau tiap ada ~10 posisi baru closed.
**Target memuaskan:** n ≥ 30–50 dan CI bawah > 0.

### Jalur 2 — Re-validasi data HISTORI (saat ubah strategi)
Pakai **hanya** kalau kamu mengubah parameter/strategi, atau mau cek relevansi
dengan kondisi pasar terbaru. **Bukan harian** — data histori statis, hasilnya
sama tiap kali dijalankan ulang.

**Cara tercepat — semua uji sekaligus (rekomendasi):**
```powershell
python -m src.ml.evaluate --top 40 --tf 1d --limit 2500 --warmup 120
```
Menjalankan simulate + validate + benchmark + track record dalam satu perintah
(data di-fetch sekali), diakhiri ringkasan verdict gabungan.

**Atau jalankan terpisah bila ingin detail per-uji:**
```powershell
# A. cek edge di sampel besar (gabung banyak coin)
python -m src.ml.simulate --top 80 --tf 4h --limit 6000

# B. uji anti-overfit (coin-split + out-of-time + bootstrap)
python -m src.ml.validate --top 30 --tf 1d --limit 2500 --warmup 120

# C. sanity check vs Buy & Hold
python -m src.ml.benchmark --top 20 --tf 1d

# D. (opsional) cari parameter robust
python -m src.ml.sweep --top 8 --tf 4h --limit 4000 --quick
```

### Ringkasan: tool mana untuk pertanyaan apa
| Pertanyaan | Perintah | Lulus jika |
|---|---|---|
| Edge nyata di histori? | `src.ml.simulate` | CI bawah > 0, n besar |
| Overfit? | `src.ml.validate` | test ≈ train, holdout positif |
| Kalah dari HODL? | `src.ml.benchmark` | menang risk-adjusted |
| Parameter terbaik? | `src.ml.sweep` | consistency ≥ 0.6 |
| **Terbukti LIVE?** | `src.main trackrecord` | **CI bawah > 0, n ≥ 30** |

> **Aturan emas:** histori hanya untuk *menyaring* ide; **live yang membuktikan**.
> `trackrecord` adalah hakim final. Jangan naikkan ukuran posisi sebelum jalur 1
> menunjukkan ✅.

---

## 12. LLM Multi-Provider

LLM mengisi narasi **Pattern Analyst** & **Analyst Opinion** (hanya untuk top
kandidat, demi hemat biaya).

- **Provider didukung:** Anthropic (Claude), OpenAI, DeepSeek, MiniMax, dan
  provider OpenAI-compatible lain (Groq/OpenRouter/Together/lokal) via `base_url`.
- **Fallback chain:** `LLM_PROVIDERS` (default `anthropic,deepseek,openai`) —
  dicoba berurutan bila gagal/rate-limit.
- **Routing per-tugas:** model murah (`LLM_CHEAP_PROVIDER`) untuk pattern,
  model kuat (`LLM_STRONG_PROVIDER`) untuk opinion final.
- **Cost guard:** `LLM_MAX_CALLS_PER_SCAN` membatasi panggilan per scan.
- Jika **tidak ada key**, bot tetap jalan; narasi LLM dilewati (no-op).

---

## 13. Pertimbangan, Batasan & Bias

Transparansi adalah bagian dari desain. Yang **harus kamu sadari**:

1. **Spot long-only:** bot tidak bisa profit saat pasar turun. Di bear market,
   diam (cash) adalah strategi. Jangan paksa cari sinyal.
2. **"Smart money" = proxy, bukan whale asli.** Tanpa on-chain berbayar, order
   book + funding hanya proksi sentimen. Bobot kecil & framing jujur.
3. **Order book mudah di-spoof.** Diperlakukan sebagai konfirmasi lemah.
4. **CVD & VWAP & Volume Profile = aproksimasi** dari OHLCV, bukan data tick/
   order-flow sejati.
5. **Backtest bisa bias:** survivorship (coin delisting tak terhitung),
   overfitting, dan dominasi regime tertentu. Walk-forward + parameter sedikit
   memitigasi, tapi *hasil masa lalu ≠ jaminan masa depan*.
6. **LLM bisa salah/halusinasi.** Narasi LLM adalah pelengkap; **angka Entry/TP/
   SL berasal dari perhitungan deterministik**, bukan dari LLM.
7. **ML ditunda** (`ENABLE_ML=false`). Probabilitas terkalibrasi baru bisa
   dipercaya setelah data sinyal live terkumpul cukup. Stub sudah disiapkan.
8. **Bukan nasihat keuangan.** Selalu pasang SL. Risiko di tanganmu.

---

## 14. Konfigurasi Lengkap

Semua via `.env` (lihat `.env.example`). Yang penting:

| Variabel | Default | Fungsi |
|---|---|---|
| `DRY_RUN` | `true` | true = tidak kirim Telegram (uji aman) |
| `TIMEZONE` | `Asia/Jakarta` | zona waktu penjadwalan |
| `PRIMARY_EXCHANGE` | `binance` | sumber data utama (via mirror) |
| `SECONDARY_EXCHANGE` | `gate` | fallback + derivatif |
| `BINANCE_USE_DATA_MIRROR` | `true` | pakai data-api.binance.vision |
| `MIN_QUOTE_VOLUME_USD` | `10000000` | filter likuiditas ($10M) |
| `SCAN_HOURS` | `7,13,19,1` | jam scan (WIB) |
| `SCAN_WORKERS` | `6` | worker paralel saat analisis universe (set `1` = sekuensial; kecilkan di VPS 1-core) |
| `TRACKING_INTERVAL_MINUTES` | `10` | audit posisi |
| `REGIME_INTERVAL_MINUTES` | `30` | update regime |
| `MIN_RR` | `1.5` | R:R minimum |
| `SCORE_THRESHOLD_BUY` | `75` | ambang BUY |
| `SCORE_THRESHOLD_WATCH` | `60` | ambang WATCHLIST |
| `ENTRY_MODE` | `pullback` | `pullback` (beli dip + rebound candle hijau, terbukti) / `breakout` |
| `PULLBACK_RSI_MAX` | `50` | masuk saat RSI cooling (mode pullback) |
| `PULLBACK_NEAR_EMA` | `0.05` | harga dlm 5% dari EMA20 (zona dip) |
| `ATR_SL_MULTIPLIER` | `2.0` | SL = harga − n×ATR |
| `TRAIL_ATR_MULTIPLIER` | `4.5` | trailing stop = peak − n×ATR setelah TP1 |
| `FIB_CONFLUENCE` | `true` | boost kecil pilar location saat harga di Fibo golden pocket (matikan: backtest `--no-fib`) |
| `MAX_OPEN_SIGNALS` | `8` | cap posisi aktif |
| `COOLDOWN_HOURS` | `24` | jeda kirim ulang per coin |
| `OVERRIDE_REGIME_GATE` | `false` | true = tetap kirim sinyal saat pasar bahaya (+ warning) |
| `OVERRIDE_MAX_SIGNALS` | `3` | batas sinyal saat mode override |
| `WEIGHT_*` | — | bobot 5 pilar scoring |
| `LLM_PROVIDERS` | `anthropic,deepseek,openai` | fallback chain |
| `ENABLE_ML` | `false` | ML (ditunda) |
| `ENABLE_ONCHAIN` | `false` | modul on-chain (berbayar) |

---

## 15. FAQ

**Kenapa bot sering tidak mengirim sinyal?**
Karena selektif. Saat regime `RISK_OFF` (BTC bearish), bot sengaja diam dan
mengirim *no-trade report*. Itu fitur, bukan bug.

**Apakah perlu API key Binance?**
Tidak untuk data publik (read-only). Key hanya menaikkan rate-limit. Bot **tidak
pernah** menempatkan order.

**Kenapa pakai data-api.binance.vision?**
Karena banyak ISP (Indonesia) memblokir `api.binance.com`. Mirror resmi ini
menyajikan data spot identik dan dapat diakses.

**Bisa ganti exchange?**
Ya, lewat CCXT. Ubah `PRIMARY_EXCHANGE`/`SECONDARY_EXCHANGE`. Pastikan exchange
tsb. menyediakan endpoint OHLCV/ticker/order book.

**Bagaimana mengaktifkan LLM?**
Isi salah satu API key (`ANTHROPIC_API_KEY`/`OPENAI_API_KEY`/`DEEPSEEK_API_KEY`/
`MINIMAX_API_KEY`) di `.env`. Tanpa key, bot tetap jalan tanpa narasi LLM.

**Apakah ini menjamin profit?**
Tidak. Tidak ada yang bisa. Bot membantu analisis & disiplin, tapi risiko tetap
ada. Selalu pasang Stop Loss dan kelola ukuran posisi.

---

🤖 *Powered by Crypto Spot Signal Bot — analisis multi-lapis, disiplin, jujur.*
