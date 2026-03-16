#!/usr/bin/env python3
"""共享的 skill `.env` 加载工具。"""

from __future__ import annotations

import os
from pathlib import Path


def get_skill_env_path() -> Path:
    """返回 skill 根目录下的 `.env` 路径。"""
    return Path(__file__).resolve().parent.parent / ".env"


def load_skill_env(*, override: bool = True) -> tuple[Path, str]:
    """加载 skill 根目录 `.env`，返回 `(path, method)`。"""
    env_path = get_skill_env_path()
    if not env_path.exists():
        return env_path, "missing"

    try:
        from dotenv import load_dotenv

        load_dotenv(env_path, override=override)
        return env_path, "dotenv"
    except ImportError:
        with env_path.open("r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                if override or key not in os.environ:
                    os.environ[key] = value
        return env_path, "manual"
