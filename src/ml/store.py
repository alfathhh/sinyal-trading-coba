"""
Stub penyimpanan model ML (versioning). Aktif saat ML diaktifkan kelak.
"""
from __future__ import annotations

import os
from typing import Optional

MODEL_DIR = "models"


def model_path(name: str, version: str = "latest") -> str:
    return os.path.join(MODEL_DIR, f"{name}_{version}.pkl")


def save_model(obj, name: str, version: str = "latest") -> None:  # pragma: no cover
    raise NotImplementedError("ML ditunda — aktifkan saat data live cukup.")


def load_model(name: str, version: str = "latest") -> Optional[object]:
    return None
