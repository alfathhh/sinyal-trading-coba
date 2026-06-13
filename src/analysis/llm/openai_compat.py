"""
Adapter OpenAI-compatible — menangani OpenAI, DeepSeek, MiniMax, Groq,
OpenRouter, Together, dan provider lokal/custom apa pun yang berbicara
protokol OpenAI Chat Completions. Cukup beda base_url + api_key + model.
"""
from __future__ import annotations

from loguru import logger

from src.analysis.llm.base import LLMClient


class OpenAICompatibleClient(LLMClient):
    def __init__(self, name: str, api_key: str, model: str, base_url: str):
        self.name = name
        self.model = model
        self._client = None
        if api_key and model:
            try:
                from openai import OpenAI
                self._client = OpenAI(api_key=api_key, base_url=base_url or None)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"{name} init gagal: {e}")

    def available(self) -> bool:
        return self._client is not None

    def generate(self, system: str, prompt: str,
                 max_tokens: int = 600, temperature: float = 0.4) -> str:
        if not self._client:
            raise RuntimeError(f"{self.name} client tidak tersedia")
        resp = self._client.chat.completions.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        )
        return (resp.choices[0].message.content or "").strip()
