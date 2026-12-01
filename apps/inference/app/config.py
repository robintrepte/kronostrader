from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# Native context windows per Kronos README (NeoQuasar model cards).
MODEL_CONTEXT: dict[str, int] = {"mini": 2048, "small": 512, "base": 512}

# Repo root .env (…/kronostrader/.env), then app-local override. In Docker the
# app lives at /app/app/config.py, so the repo-root parent may not exist.
_PARENTS = Path(__file__).resolve().parents
_ROOT_ENV = _PARENTS[3] / ".env" if len(_PARENTS) > 3 else None
_LOCAL_ENV = _PARENTS[1] / ".env"
_ENV_FILES = tuple(
    str(p) for p in (_ROOT_ENV, _LOCAL_ENV) if p is not None and p.is_file()
) or (".env",)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    kronos_model_size: Literal["small", "base", "mini"] = "base"
    # 0 = use the model's native context window (mini: 2048, small/base: 512).
    # Larger values are capped to the native window.
    max_context: int = 0
    use_gpu: bool = False
    inference_host: str = "0.0.0.0"
    inference_port: int = 8000
    log_level: str = "INFO"

    @property
    def model_id(self) -> str:
        return {
            "small": "NeoQuasar/Kronos-small",
            "base": "NeoQuasar/Kronos-base",
            "mini": "NeoQuasar/Kronos-mini",
        }[self.kronos_model_size]

    @property
    def tokenizer_id(self) -> str:
        if self.kronos_model_size == "mini":
            return "NeoQuasar/Kronos-Tokenizer-2k"
        return "NeoQuasar/Kronos-Tokenizer-base"

    @property
    def native_context(self) -> int:
        return MODEL_CONTEXT[self.kronos_model_size]

    @property
    def effective_max_context(self) -> int:
        if self.max_context <= 0:
            return self.native_context
        return min(self.max_context, self.native_context)

    @property
    def device(self) -> str:
        if not self.use_gpu:
            return "cpu"
        import torch

        if torch.cuda.is_available():
            return "cuda:0"
        mps = getattr(torch.backends, "mps", None)
        if mps is not None and mps.is_available():
            return "mps"
        logger.warning("USE_GPU=true but no CUDA/MPS device found; falling back to CPU")
        return "cpu"


@lru_cache
def get_settings() -> Settings:
    return Settings()
