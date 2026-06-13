"""
Router LLM multi-provider.

  - membangun klien sesuai .env (anthropic + OpenAI-compatible: openai/deepseek/
    minimax/custom)
  - fallback chain sesuai LLM_PROVIDERS (mis. anthropic -> deepseek -> openai)
  - routing per-tugas: model murah (pattern massal) vs model kuat (opinion final)
  - cost guard: batasi panggilan per scan (LLM_MAX_CALLS_PER_SCAN)
  - enrich(res): isi pattern_text & opinion_text ke dict kandidat
"""
from __future__ import annotations

from typing import Dict, List, Optional

from loguru import logger

from config import settings
from src.analysis.llm.base import LLMClient
from src.analysis.llm.anthropic_client import AnthropicClient
from src.analysis.llm.openai_compat import OpenAICompatibleClient
from src.analysis.llm.prompts import (
    SYSTEM_PATTERN, SYSTEM_OPINION, build_data_summary,
)


class LLMRouter:
    def __init__(self):
        self._clients: Dict[str, LLMClient] = {}
        self._calls = 0
        self._build_clients()

    def _build_clients(self) -> None:
        # Anthropic
        a = AnthropicClient()
        if a.available():
            self._clients["anthropic"] = a
        # OpenAI
        o = OpenAICompatibleClient("openai", settings.openai_api_key,
                                   settings.openai_model, settings.openai_base_url)
        if o.available():
            self._clients["openai"] = o
        # DeepSeek
        d = OpenAICompatibleClient("deepseek", settings.deepseek_api_key,
                                   settings.deepseek_model, settings.deepseek_base_url)
        if d.available():
            self._clients["deepseek"] = d
        # MiniMax
        m = OpenAICompatibleClient("minimax", settings.minimax_api_key,
                                   settings.minimax_model, settings.minimax_base_url)
        if m.available():
            self._clients["minimax"] = m
        # custom generic
        c = OpenAICompatibleClient("custom", settings.custom_llm_api_key,
                                   settings.custom_llm_model, settings.custom_llm_base_url)
        if c.available():
            self._clients["custom"] = c

        if self._clients:
            logger.info(f"LLM aktif: {list(self._clients.keys())}")
        else:
            logger.warning("Tidak ada LLM provider aktif (semua key kosong)")

    def reset_budget(self) -> None:
        self._calls = 0

    def _order(self, prefer: Optional[str] = None) -> List[str]:
        chain = list(settings.llm_providers_list)
        if prefer and prefer in self._clients:
            chain = [prefer] + [p for p in chain if p != prefer]
        return [p for p in chain if p in self._clients]

    def _generate(self, system: str, prompt: str, prefer: Optional[str],
                  max_tokens: int) -> Optional[str]:
        if not settings.llm_enabled:
            return None
        if self._calls >= settings.llm_max_calls_per_scan:
            logger.warning("LLM budget habis untuk scan ini")
            return None
        for provider in self._order(prefer):
            client = self._clients[provider]
            try:
                self._calls += 1
                out = client.generate(system, prompt, max_tokens=max_tokens)
                if out:
                    return out
            except Exception as e:  # noqa: BLE001
                logger.warning(f"LLM {provider} gagal: {e}; coba fallback")
        return None

    def enrich(self, res: dict) -> dict:
        """Tambahkan pattern_text (provider murah) & opinion_text (provider kuat)."""
        if not self._clients or not settings.llm_enabled:
            return res
        summary = build_data_summary(res)
        pattern = self._generate(SYSTEM_PATTERN, summary,
                                 prefer=settings.llm_cheap_provider, max_tokens=160)
        opinion = self._generate(SYSTEM_OPINION, summary,
                                 prefer=settings.llm_strong_provider, max_tokens=320)
        if pattern:
            res["pattern_text"] = pattern
        if opinion:
            res["opinion_text"] = opinion
        return res


_router: Optional[LLMRouter] = None


def get_router() -> LLMRouter:
    global _router
    if _router is None:
        _router = LLMRouter()
    return _router
