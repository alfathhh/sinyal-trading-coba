"""Adapter Anthropic (Claude)."""
from __future__ import annotations

from loguru import logger

from config import settings
from src.analysis.llm.base import LLMClient


class AnthropicClient(LLMClient):
    name = "anthropic"

    def __init__(self):
        self.model = settings.anthropic_model
        self._client = None
        if settings.anthropic_api_key:
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Anthropic init gagal: {e}")

    def available(self) -> bool:
        return self._client is not None

    def generate(self, system: str, prompt: str,
                 max_tokens: int = 600, temperature: float = 0.4) -> str:
        if not self._client:
            raise RuntimeError("Anthropic client tidak tersedia")
        resp = self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(
            block.text for block in resp.content if getattr(block, "type", "") == "text"
        ).strip()
