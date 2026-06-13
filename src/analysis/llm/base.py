"""
Interface dasar untuk klien LLM. Semua provider mengimplementasikan generate().
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional


class LLMClient(ABC):
    name: str = "base"
    model: str = ""

    @abstractmethod
    def generate(self, system: str, prompt: str,
                 max_tokens: int = 600, temperature: float = 0.4) -> str:
        ...

    def available(self) -> bool:
        return False
