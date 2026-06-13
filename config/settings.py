"""
Konfigurasi terpusat. Membaca dari .env (via pydantic-settings) dan
menyediakan default yang aman. Diimpor di seluruh aplikasi sebagai `settings`.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ── Umum ───────────────────────────────────────────────────────
    timezone: str = "Asia/Jakarta"
    log_level: str = "INFO"
    dry_run: bool = True

    # ── Exchange ───────────────────────────────────────────────────
    primary_exchange: str = "binance"
    secondary_exchange: str = "gate"
    # Banyak ISP (mis. Indonesia) memblokir api.binance.com. Mirror data
    # publik resmi data-api.binance.vision tetap dapat diakses (read-only).
    binance_use_data_mirror: bool = True
    binance_api_key: str = ""
    binance_api_secret: str = ""
    bitget_api_key: str = ""
    bitget_api_secret: str = ""
    bitget_api_password: str = ""

    # ── Universe ───────────────────────────────────────────────────
    quote_asset: str = "USDT"
    min_quote_volume_usd: float = 10_000_000
    max_spread_pct: float = 0.5

    # ── Telegram ───────────────────────────────────────────────────
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # ── LLM ────────────────────────────────────────────────────────
    llm_providers: str = "anthropic,deepseek,openai"
    llm_enabled: bool = True
    llm_max_calls_per_scan: int = 20
    llm_cheap_provider: str = "deepseek"
    llm_strong_provider: str = "anthropic"

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-sonnet-20241022"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    openai_base_url: str = "https://api.openai.com/v1"
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-chat"
    deepseek_base_url: str = "https://api.deepseek.com"
    minimax_api_key: str = ""
    minimax_model: str = "abab6.5s-chat"
    minimax_base_url: str = "https://api.minimax.chat/v1"
    custom_llm_api_key: str = ""
    custom_llm_model: str = ""
    custom_llm_base_url: str = ""

    # ── Penjadwalan ────────────────────────────────────────────────
    scan_hours: str = "7,13,19,1"
    scan_buffer_seconds: int = 45
    tracking_interval_minutes: int = 10
    regime_interval_minutes: int = 30
    # jumlah worker paralel saat analisis universe (I/O-bound). Konservatif agar
    # ramah rate-limit & VPS 1-core. Set 1 untuk paksa sekuensial.
    scan_workers: int = 6

    # ── Sinyal / risiko ────────────────────────────────────────────
    min_rr: float = 1.5
    score_threshold_buy: float = 75
    score_threshold_watch: float = 60
    atr_sl_multiplier: float = 2.0
    max_open_signals: int = 8
    cooldown_hours: int = 24
    # ── Position sizing (saran ukuran posisi berbasis risiko) ──────
    # Modal trading & risiko per posisi. Sizing = (equity × risk%) / (entry-SL).
    # Set account_equity_usd > 0 untuk menampilkan saran sizing di sinyal.
    account_equity_usd: float = 0.0   # 0 = jangan tampilkan saran sizing
    risk_per_trade_pct: float = 1.0   # risiko per trade (% dari equity)
    # Bila true: saat regime RISK_OFF/HIGH_VOL, bot TETAP analisis & kirim sinyal
    # tapi dengan WARNING mencolok (kamu yang putuskan). Default false = aman
    # (bot diam saat pasar bahaya). Hati-hati: melawan tren BTC = risiko tinggi.
    override_regime_gate: bool = False
    # batasi jumlah sinyal saat override (lebih ketat karena kondisi bahaya)
    override_max_signals: int = 3

    # ── Strategi entry (selaras hasil riset: pullback > breakout) ───
    # "pullback" = beli dip dalam uptrend (terbukti lebih baik di backtest)
    # "breakout" = beli kekuatan (logika lama)
    entry_mode: str = "pullback"
    pullback_rsi_max: float = 50.0    # masuk saat RSI cooling
    pullback_near_ema: float = 0.05   # harga dlm X% dari EMA20 (zona dip)
    # trailing setelah TP1 (kunci TP1 lalu ikuti harga sejauh n×ATR)
    trail_atr_multiplier: float = 4.5
    # partial exit di TP1: jual sebagian (mis. 0.5 = 50%) saat TP1, trail sisanya.
    # 0.0 = nonaktif (perilaku lama: kunci penuh & trail semua). Realized P&L
    # menjadi rata-rata tertimbang antara profit TP1 (porsi terjual) & exit akhir.
    tp1_partial_pct: float = 0.0
    # konfluensi Fibonacci: boost kecil pilar location saat harga di golden
    # pocket (0.5–0.618). True = aktif (selaras backtest). Matikan untuk A/B test.
    fib_confluence: bool = True

    # ── Parameter strategi tambahan (SATU SUMBER untuk live & backtest) ──
    # Ini knob yang dipakai engine backtest/evaluate/sweep. Dengan menaruhnya di
    # sini, hasil sweep cukup ditulis ke .env lalu re-`evaluate` -> live & riset
    # otomatis selaras (tak perlu edit kode). CLI flag backtest tetap bisa
    # override per-run untuk A/B test.
    exit_mode: str = "trail"          # "trail" (TP1 lock+trailing ATR) | "fixed" (TP1/TP2/SL)
    adx_min: float = 20.0             # ambang ADX minimum untuk entry
    bt_score_threshold: float = 0.10  # ambang skor pilar tergabung [-1,+1] (backtest)
    tp1_atr_mult: float = 1.5         # fallback TP1 = entry + n×ATR bila tak ada resistance
    tp2_atr_mult: float = 3.0         # TP2 = entry + n×ATR (mode fixed)
    require_mtf: bool = True          # butuh konfirmasi TF lebih tinggi
    btc_gate: bool = True             # tolak entry saat BTC bear/structure-break
    rsi_low: float = 40.0             # window RSI bawah (mode breakout)
    rsi_high: float = 72.0            # window RSI atas (mode breakout)
    # regime lokal coin yang diizinkan untuk entry (backtest), pisah koma
    allowed_regimes: str = "BULL_TREND,BULL_WEAK,RANGING"

    # ── Timeframe ──────────────────────────────────────────────────
    # Selaras hasil riset: edge ada di SWING (timeframe tinggi), bukan intraday.
    # Generator di 4H dengan konfirmasi Daily; Daily(1d) paling kuat untuk major.
    tf_macro: str = "1w"      # izin (tren makro, mingguan)
    tf_setup: str = "1d"      # arah/struktur (harian)
    tf_trigger: str = "4h"    # trigger/generator (swing, bukan scalping)
    ohlcv_limit: int = 300    # jumlah candle yang diambil per TF

    # ── Database ───────────────────────────────────────────────────
    database_url: str = "sqlite:///signals.db"

    # ── Modul opsional ─────────────────────────────────────────────
    enable_onchain: bool = False
    glassnode_api_key: str = ""
    cryptoquant_api_key: str = ""
    enable_ml: bool = False

    # ── Bobot pilar scoring (jumlah = 1.0) ─────────────────────────
    weight_trend: float = 0.25
    weight_momentum: float = 0.20
    weight_volume: float = 0.20
    weight_location: float = 0.20
    weight_smartmoney: float = 0.15

    @field_validator("log_level")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @property
    def scan_hours_list(self) -> List[int]:
        return [int(h.strip()) for h in self.scan_hours.split(",") if h.strip()]

    @property
    def llm_providers_list(self) -> List[str]:
        return [p.strip().lower() for p in self.llm_providers.split(",") if p.strip()]

    @property
    def pillar_weights(self) -> dict:
        return {
            "trend": self.weight_trend,
            "momentum": self.weight_momentum,
            "volume": self.weight_volume,
            "location": self.weight_location,
            "smartmoney": self.weight_smartmoney,
        }

    @property
    def allowed_regimes_tuple(self) -> tuple:
        return tuple(r.strip() for r in self.allowed_regimes.split(",") if r.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
