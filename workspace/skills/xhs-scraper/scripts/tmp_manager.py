#!/usr/bin/env python3
"""统一临时文件管理模块。

集中管理 xhs-scraper skill 运行中产生的所有临时文件和目录：
- CSV 结果表格
- 二维码截图
- Feishu 上传前的附件图片
- 去重历史记录
- 日志文件
"""

from __future__ import annotations

import time
from pathlib import Path

from log_config import setup_logger

logger = setup_logger("tmp")

# ── 路径常量（统一到 scripts/tmp/ 下） ──

BASE_DIR = Path(__file__).resolve().parent
SKILL_DIR = BASE_DIR.parent
TMP_DIR = BASE_DIR / "tmp"

TABLE_DIR = TMP_DIR / "tables"
ATTACHMENT_DIR = TMP_DIR / "bitable_attachments"
LOG_DIR = TMP_DIR / "logs"
HISTORY_FILE = TMP_DIR / "scraped_history.jsonl"
QR_SCREENSHOT_PATH = TMP_DIR / "xhs_login_qr.png"

CHROME_PROFILE_DIR = SKILL_DIR / "chrome-profile"

# CSV 列定义
CSV_COLUMNS = [
    "笔记标题",
    "账号名称",
    "笔记内容",
    "笔记标签",
    "点赞数",
    "收藏数",
    "评论数",
    "笔记图片",
    "笔记链接",
    "笔记发布时间",
    "采集时间",
]


def ensure_dirs() -> None:
    """确保所有临时目录存在。"""
    for d in (TMP_DIR, TABLE_DIR, ATTACHMENT_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def _remove_files_in_dir(directory: Path, pattern: str = "*") -> int:
    """删除目录下匹配 pattern 的文件，返回删除数量。"""
    if not directory.is_dir():
        return 0
    removed = 0
    for path in directory.glob(pattern):
        try:
            if path.is_file():
                path.unlink()
                removed += 1
        except Exception:
            pass
    return removed


def cleanup_qr_screenshots() -> int:
    """删除历史二维码截图，避免误用旧图。"""
    ensure_dirs()
    removed = 0
    for pattern in ("xhs_login_qr*.png",):
        removed += _remove_files_in_dir(TMP_DIR, pattern)
    if removed:
        logger.info("清理二维码截图: %d 个", removed)
    return removed


def cleanup_tables() -> int:
    """删除历史 CSV 表格文件。"""
    ensure_dirs()
    removed = _remove_files_in_dir(TABLE_DIR)
    if removed:
        logger.info("清理历史表格: %d 个", removed)
    return removed


def cleanup_attachments() -> int:
    """清理 Feishu 上传后的临时附件图片。"""
    ensure_dirs()
    removed = _remove_files_in_dir(ATTACHMENT_DIR)
    if removed:
        logger.info("清理附件图片: %d 个", removed)
    return removed


def cleanup_history() -> bool:
    """清理去重历史文件。"""
    if HISTORY_FILE.exists():
        try:
            HISTORY_FILE.unlink()
            logger.info("清理去重历史文件")
            return True
        except Exception:
            pass
    return False


def cleanup_stale_logs(max_age_days: int = 7) -> int:
    """清理超龄日志文件。"""
    if not LOG_DIR.is_dir():
        return 0
    cutoff = time.time() - max_age_days * 86400
    removed = 0
    for path in LOG_DIR.iterdir():
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except Exception:
            pass
    if removed:
        logger.info("清理超龄日志: %d 个 (>%d 天)", removed, max_age_days)
    return removed


def cleanup_before_run() -> dict:
    """运行前标准清理：历史表格、二维码、去重文件、附件图片。

    Returns:
        清理统计字典。
    """
    ensure_dirs()
    result = {
        "removed_table_files": cleanup_tables(),
        "removed_qr_files": cleanup_qr_screenshots(),
        "removed_attachment_files": cleanup_attachments(),
        "removed_history": cleanup_history(),
        "removed_stale_logs": cleanup_stale_logs(),
    }
    logger.info(
        "运行前清理完成: 表格=%d, 二维码=%d, 附件=%d, 超龄日志=%d",
        result["removed_table_files"],
        result["removed_qr_files"],
        result["removed_attachment_files"],
        result["removed_stale_logs"],
    )
    return result


def cleanup_legacy_tmp() -> int:
    """清理 skill 根目录下的旧版 tmp 文件(notify_debug.log, sync.log, test_image.jpg)。

    这些文件在日志系统改造后不再需要。仅在首次运行时调用。
    """
    legacy_dir = SKILL_DIR / "tmp"
    if not legacy_dir.is_dir():
        return 0
    removed = 0
    legacy_files = ("notify_debug.log", "sync.log", "test_image.jpg")
    for name in legacy_files:
        path = legacy_dir / name
        try:
            if path.is_file():
                path.unlink()
                removed += 1
        except Exception:
            pass
    if removed:
        logger.info("清理旧版 tmp 文件: %d 个", removed)
    return removed
