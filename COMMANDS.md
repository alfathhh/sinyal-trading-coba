# COMMANDS — Referensi Perintah & Parameter

Dokumen referensi semua perintah bot: cara jalanin, parameter, dan fungsinya.

> Catatan jalankan dari folder root projek. Di Windows PowerShell set dulu:
> ```powershell
> $env:PYTHONPATH="D:\Code\kripto trading"
> $env:PYTHONUTF8="1"   # agar emoji tampil benar di console
> ```
> Di Linux/VPS cukup `export PYTHONPATH=$(pwd)`.

---

## Daftar Isi
- [A. Perintah Operasional (`src.main`)](#a-perintah-operasional-srcmain)
- [B. Perintah Riset & Evaluasi (`src.ml.*`)](#b-perintah-riset--evaluasi-srcml)
- [C. Tabel Cepat: tool mana untuk apa](#c-tabel-cepat-tool-mana-untuk-apa)
- [D. Mana yang boleh di VPS vs PC](#d-mana-yang-boleh-di-vps-vs-pc)

---

## A. Perintah Operasional (`src.main`)

Bot utama. Format: `python -m src.main <command> [opsi]`

| Command | Fungsi |
|---|---|
| `run` | Jalankan scheduler 24/7 (scan 4x/hari + tracking 10m + regime 30m). Ini mode produksi. |
| `scan` | Jalankan SATU kali scan sinyal (untuk uji). |
| `track` | Audit posisi terbuka SATU kali (cek TP/SL/trailing). |
| `regime` | Cek kondisi pasar (regime BTC) sekarang. |
| `test-telegram` | Kirim pesan uji ke Telegram (cek koneksi). |
| `demo-signal` | Kirim SINYAL CONTOH (dummy) ke Telegram untuk uji tampilan. |
| `trackrecord` | Evaluasi track record sinyal LIVE terealisasi (forward test). |

**Opsi:**
| Opsi | Berlaku di | Default | Fungsi |
|---|---|---|---|
| `--max-coins N` | `scan` | semua | Batasi jumlah coin yang dianalisis (uji cepat). |

**Contoh:**
```powershell
python -m src.main run                  # produksi 24/7
python -m src.main scan --max-coins 20  # uji scan 20 coin
python -m src.main track                # audit posisi sekali
python -m src.main regime               # lihat kondisi BTC sekarang
python -m src.main test-telegram        # tes koneksi Telegram (pesan singkat)
python -m src.main demo-signal          # kirim contoh sinyal lengkap ke Telegram
python -m src.main trackrecord          # hasil live nyata (hakim final)
```

> **Untuk coba kirim sinyal:** set `DRY_RUN=false` di `.env` (isi token dulu),
> lalu `python -m src.main demo-signal` → contoh sinyal lengkap masuk ke
> Telegram-mu. Atau `scan --max-coins 20` untuk coba sinyal asli (kalau pasar
> mendukung).

> **DRY_RUN** (di `.env`, default `true`): saat `true` pesan dicetak ke log,
> TIDAK dikirim ke Telegram. Set `false` untuk produksi.

---

## B. Perintah Riset & Evaluasi (`src.ml.*`)

Tool analisis/validasi. Berat — jalankan di PC, bukan VPS.

### 0. `src.ml.evaluate` — ⭐ SEMUA UJI SEKALIGUS (rekomendasi)
Jalankan simulate + validate + benchmark + track record dalam SATU perintah.
Data OHLCV di-fetch sekali (hemat waktu), diakhiri ringkasan verdict gabungan.
Ini cara tercepat evaluasi menyeluruh tanpa run satu-satu.

```powershell
python -m src.ml.evaluate --top 40 --tf 1d --limit 2500 --warmup 120
python -m src.ml.evaluate --symbols "BTC/USDT,ETH/USDT,SOL/USDT" --tf 1d
```

| Parameter | Default | Fungsi |
|---|---|---|
| `--top N` | `40` | Jumlah coin teratas universe. |
| `--symbols` | — | Daftar coin manual (pisah koma), override `--top`. |
| `--tf` | `1d` | Timeframe. |
| `--limit` | `2500` | Jumlah candle histori. |
| `--warmup` | `120` | Bar awal untuk hitung indikator. |

Output: hasil tiap uji + **RINGKASAN VERDICT** (edge histori / vs HODL / terbukti
live) untuk keputusan cepat.

### 1. `src.ml.backtest` — Backtest satu/banyak coin
Uji strategi di data histori. Output: WR, Profit Factor, expectancy, breakdown
exit & per-regime, verdict. Hasil disimpan ke `reports/backtest/` + DB.

```powershell
python -m src.ml.backtest --symbol BTC/USDT --tf 4h --limit 6000
python -m src.ml.backtest --symbol SOL/USDT --tf 1d --walk
python -m src.ml.backtest --top 10 --tf 4h --limit 6000
```

| Parameter | Default | Fungsi |
|---|---|---|
| `--symbol` | `BTC/USDT` | Coin yang diuji (format `BASE/QUOTE`). |
| `--tf` | `4h` | Timeframe candle (`1d`/`4h`/`1h`/dll). |
| `--limit` | `6000` | Jumlah candle histori (>1000 pakai paginasi). |
| `--walk` | off | Mode walk-forward (uji per-fold out-of-sample). |
| `--top N` | `0` | Backtest N coin teratas universe (abaikan `--symbol`). |
| `--no-save` | off | Jangan simpan hasil ke file/DB. |
| `--atr-mult` | `2.0` | Stop Loss = harga − n×ATR (selaras default live). |
| `--min-rr` | `1.5` | Risk:Reward minimum (buang sinyal di bawahnya). |
| `--score-th` | `0.10` | Ambang skor pilar tergabung [-1,+1]. |
| `--adx-min` | `20.0` | ADX minimum (kekuatan tren). |
| `--rsi-low` | `40.0` | Batas bawah RSI (mode breakout). |
| `--rsi-high` | `72.0` | Batas atas RSI (mode breakout). |
| `--no-mtf` | off | Matikan konfirmasi multi-timeframe. |
| `--no-btc-gate` | off | Matikan BTC macro gate (uji edge alt independen dari BTC, mis. alt season). |
| `--no-fib` | off | Matikan konfluensi Fibonacci golden pocket (A/B test apakah Fibo nambah edge). |
| `--regimes` | `BULL_TREND,BULL_WEAK,RANGING` | Regime yang diizinkan (pisah koma). |

> **Catatan validitas:** secara default backtest memakai **BTC macro gate** &
> **konfluensi Fibonacci** yang IDENTIK dengan bot live, jadi angkanya cerminan
> nyata (bukan best-case). Pakai `--no-btc-gate` / `--no-fib` untuk A/B test
> kontribusi tiap komponen. Contoh:
> ```powershell
> python -m src.ml.backtest --top 100 --tf 1d --limit 2500              # default (seperti live)
> python -m src.ml.backtest --top 100 --tf 1d --limit 2500 --no-btc-gate  # tanpa gate BTC
> python -m src.ml.backtest --top 100 --tf 1d --limit 2500 --no-fib       # tanpa konfluensi Fibo
> ```

### 2. `src.ml.simulate` — Simulasi/training pool besar
Gabungkan trade banyak coin jadi satu pool besar untuk evaluasi statistik
(atasi masalah sampel kecil). Bisa loop berkala. Hasil ke `reports/sim/`.

```powershell
python -m src.ml.simulate --top 80 --tf 4h --limit 6000
python -m src.ml.simulate --top 80 --tf 4h --loop --every 3600
```

| Parameter | Default | Fungsi |
|---|---|---|
| `--top N` | `80` | Jumlah coin teratas universe yang disimulasikan. |
| `--tf` | `1d` | Timeframe. |
| `--limit` | `2500` | Jumlah candle histori. |
| `--warmup` | `120` | Bar awal untuk hitung indikator (tidak ditradingkan). |
| `--loop` | off | Ulang berkala (refresh data tiap iterasi). |
| `--every` | `3600` | Detik antar iterasi saat `--loop`. |
| `--iterations` | `0` | Batas iterasi (0 = tak terbatas). |

### 3. `src.ml.validate` — Validasi anti-overfit
Tiga uji: coin-split (train/test disjoint), out-of-time holdout, bootstrap CI.
Mendeteksi apakah edge nyata atau cuma overfit/kebetulan.

```powershell
python -m src.ml.validate --top 30 --tf 1d --limit 2500 --warmup 120
```

| Parameter | Default | Fungsi |
|---|---|---|
| `--top N` | `30` | Jumlah coin (dibagi train/test). |
| `--symbols` | — | Daftar coin manual (pisah koma), override `--top`. |
| `--tf` | `1d` | Timeframe. |
| `--limit` | `2500` | Jumlah candle histori. |
| `--warmup` | `120` | Bar awal untuk indikator. |

### 4. `src.ml.benchmark` — Strategi vs Buy & Hold
Sanity check: apakah strategi mengalahkan sekadar HODL? Ukur juga
time-in-market & return per eksposur.

```powershell
python -m src.ml.benchmark --top 20 --tf 1d --limit 2500 --warmup 120
```

| Parameter | Default | Fungsi |
|---|---|---|
| `--top N` | `20` | Jumlah coin. |
| `--symbols` | — | Daftar coin manual (pisah koma). |
| `--tf` | `1d` | Timeframe. |
| `--limit` | `2500` | Jumlah candle. |
| `--warmup` | `120` | Bar awal untuk indikator. |

### 5. `src.ml.sweep` — Cari parameter robust
Uji grid parameter × banyak coin × walk-forward, ranking by robustness
(konsisten lintas fold & coin, anti-overfit). Hasil ke `reports/sweep/`.

```powershell
python -m src.ml.sweep --top 8 --tf 4h --limit 4000 --quick
python -m src.ml.sweep --symbols "BTC/USDT,ETH/USDT,SOL/USDT" --tf 4h
```

| Parameter | Default | Fungsi |
|---|---|---|
| `--top N` | `8` | Jumlah coin teratas universe. |
| `--symbols` | — | Daftar coin manual (pisah koma). |
| `--tf` | `4h` | Timeframe. |
| `--limit` | `4000` | Jumlah candle. |
| `--folds` | `4` | Jumlah segmen walk-forward. |
| `--quick` | off | Grid lebih kecil (lebih cepat). |

### 6. `src.ml.research` — Harness eksperimen config
Bandingkan beberapa config kandidat pada banyak coin (untuk iterasi improve).
Edit `build_candidates()` di kode untuk mengganti kandidat.

```powershell
python -m src.ml.research --top 20 --tf 1d --warmup 120 --experiment configs
```

| Parameter | Default | Fungsi |
|---|---|---|
| `--top N` | `20` | Jumlah coin. |
| `--tf` | `4h` | Timeframe. |
| `--limit` | `5000` | Jumlah candle. |
| `--warmup` | `210` | Bar awal untuk indikator. |
| `--experiment` | `baseline` | `baseline` (config default) / `configs` (bandingkan kandidat). |

---

## C. Tabel Cepat: tool mana untuk apa

| Pertanyaan | Perintah | Lulus jika |
|---|---|---|
| Edge nyata di histori? | `src.ml.simulate` | CI bawah > 0, n besar |
| Overfit nggak? | `src.ml.validate` | test ≈ train, holdout positif |
| Kalah dari HODL? | `src.ml.benchmark` | menang risk-adjusted |
| Parameter terbaik? | `src.ml.sweep` | consistency ≥ 0.6 |
| Bandingkan ide config? | `src.ml.research` | — (eksplorasi) |
| Backtest 1 coin detail? | `src.ml.backtest` | WR/PF/verdict |
| **Semua uji sekaligus?** | `src.ml.evaluate` | lihat ringkasan verdict |
| **Terbukti LIVE?** | `src.main trackrecord` | **CI bawah > 0, n ≥ 30** |

> **Aturan emas:** histori untuk *menyaring* ide; **live yang membuktikan**.
> `trackrecord` adalah hakim final.

---

## D. Mana yang boleh di VPS vs PC

**VPS (RAM 2GB/1 core) — ringan, 24/7:**
```
python -m src.main run          # bot kirim sinyal
python -m src.main track
python -m src.main regime
python -m src.main trackrecord  # evaluasi hasil live
```

**PC (berat, sesekali) — riset & validasi:**
```
python -m src.ml.evaluate    # ⭐ semua uji sekaligus (rekomendasi)
python -m src.ml.simulate / validate / benchmark / sweep / research / backtest
```

> Alur: tuning/validasi di PC → kalau dapat parameter bagus, edit `.env` di VPS
> → `sudo systemctl restart cryptobot`. Tidak perlu ubah kode.

---

## E. Alur penggunaan ringkas

```
1. Setup     : pip install -r requirements.txt → copy .env → isi token
2. Validasi  : (PC) python -m src.ml.evaluate   ← semua uji sekaligus
3. Deploy    : (VPS) python -m src.main run   (DRY_RUN dulu)
4. Evaluasi  : (VPS) python -m src.main trackrecord  (berkala)
5. Iterasi   : nemu parameter baik di PC → edit .env VPS → restart
```

Lihat `README.md` untuk penjelasan konsep, definisi analisis, dan detail strategi.
