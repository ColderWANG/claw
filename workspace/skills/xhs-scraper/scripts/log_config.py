#!/usr/bin/env python3
"""统一日志配置模块。

为 xhs-scraper skill 的所有脚本提供一致的日志基础设施：
- 带时间戳和级别的格式化输出
- 控制台 + 文件双通道
- 文件自动轮转（RotatingFileHandler）
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

# 日志文件存放目录
_LOG_DIR = Path(__file__).resolve().parent / "tmp" / "logs"

# 默认格式
_LOG_FORMAT = "[%(asctime)s] %(levelname)-5s [%(name)s] %(message)s"
_LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# 文件轮转参数
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
_BACKUP_COUNT = 3

# 避免重复初始化
_initialized_loggers: set[str] = set()


def setup_logger(
    name: str,
    *,
    level: int = logging.INFO,
    log_dir: Path | str | None = None,
    max_bytes: int = _MAX_BYTES,
    backup_count: int = _BACKUP_COUNT,
    console: bool = True,
) -> logging.Logger:
    """创建或获取指定名称的 logger，附带控制台和文件处理器。

    Args:
        name: logger 名称，也用作日志文件名（``{name}.log``）。
        level: 日志级别，默认 INFO。
        log_dir: 日志文件目录，默认 ``scripts/tmp/logs/``。
        max_bytes: 单个日志文件最大字节数。
        backup_count: 轮转保留文件数。
        console: 是否同时输出到控制台。

    Returns:
        配置好的 ``logging.Logger`` 实例。
    """
    if name in _initialized_loggers:
        return logging.getLogger(name)

    logger = logging.getLogger(name)
    logger.setLevel(level)
    # 阻止日志向 root logger 传播（避免重复输出）
    logger.propagate = False

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_LOG_DATE_FORMAT)

    # ── 控制台处理器 ──
    if console:
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    # ── 文件处理器（自动轮转） ──
    target_dir = Path(log_dir) if log_dir else _LOG_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        target_dir / f"{name}.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    _initialized_loggers.add(name)
    return logger
