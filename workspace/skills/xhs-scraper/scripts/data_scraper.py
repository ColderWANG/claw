#!/usr/bin/env python3
"""
小红书抓取脚本（Playwright + BitBrowser）。

脚本核心流程：
1) 通过 BitBrowser API 打开指定浏览器配置，并用 CDP 连接到该窗口。
2) 进入小红书目标页面，复用 BitBrowser 里已有的登录态。
3) 若检测到未登录，则截图二维码区域并轮询等待扫码登录完成。
4) 登录成功后立即把最新 cookie 回写到 BitBrowser，避免下次会话丢状态。
5) 在已登录上下文中执行主页/关键词抓取，并输出 CSV 结果。
"""

from __future__ import annotations

import argparse
import csv
import json
import mimetypes
import os
import random
import re
import shutil
import socket
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urlparse
from urllib.request import Request, urlopen

from http_client import http_get_json as _http_get_json
from http_client import http_post_json as _http_post_json
from log_config import setup_logger
from tmp_manager import (
    CHROME_PROFILE_DIR,
    CSV_COLUMNS,
    HISTORY_FILE,
    QR_SCREENSHOT_PATH,
    SKILL_DIR,
    TABLE_DIR,
    TMP_DIR,
    cleanup_before_run,
    cleanup_qr_screenshots,
)

logger = setup_logger("scraper")

# ---- 短链域名白名单 ----
_XHS_SHORT_LINK_HOSTS = {"xhslink.com", "www.xhslink.com"}

BITBROWSER_BASE_URL = "http://127.0.0.1:52008"
DEFAULT_XHS_URL = "https://www.xiaohongshu.com/explore"
DEFAULT_BROWSER_MODE = "bitbrowser"
CHROME_DEBUG_HOST = "127.0.0.1"
CHROME_DEBUG_PORT = 9222
CHROME_STARTUP_TIMEOUT_SEC = 15
CHROME_BINARY_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome",
    "chromium",
    "chromium-browser",
)
LOGIN_KEYWORDS = ("扫码登录", "手机号登录", "登录即可查看", "获取验证码", "登录后查看")
XHS_AUTH_COOKIE_NAMES = ("web_session", "id_token")
MAX_NOTE_CONTENT_LEN = 20000
LOGIN_RETRY_TIMEOUT_SEC = 300
NOTE_CONTENT_NOISE = (
    "为你推荐更多精彩",
    "搜索最新种草、拔草信息",
    "登录即可查看",
    "扫码登录",
    "手机号登录",
    "打开小红书查看全部评论",
)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CHROME_USER_DATA_DIR = CHROME_PROFILE_DIR


# 这些错误一旦出现，通常说明当前浏览器上下文已经不可恢复，继续在当前任务里重试只会制造噪音。
IMMEDIATE_ABORT_ERROR_MARKERS = (
    "target page, context or browser has been closed",
    "target closed",
    "page closed",
    "has been closed",
    "context closed",
    "execution context was destroyed",
    "unknown error",
    "未知错误",
)


def _classify_immediate_abort_error(detail) -> str:
    """把异常文本归类为需要立即中断任务的致命错误。"""
    text = str(detail or "").strip()
    lower = text.lower()
    if any(token in lower for token in (
        "target page, context or browser has been closed",
        "target closed",
        "page closed",
        "has been closed",
        "context closed",
        "execution context was destroyed",
    )):
        return "page_closed"
    if "unknown error" in lower or "未知错误" in text:
        return "unknown_error"
    return ""


def _raise_if_immediate_abort(exc: Exception) -> None:
    """在局部容错逻辑里识别致命错误，避免页面被关闭后还继续当前任务。"""
    error_type = _classify_immediate_abort_error(exc)
    if error_type:
        raise RuntimeError(f"{error_type}: {exc}") from exc


def _normalize_image_url(url: str) -> str:
    """标准化图片 URL，便于去重与落盘。"""
    value = str(url or "").strip()
    if not value:
        return ""
    if value.startswith("//"):
        value = f"https:{value}"
    return value


def _image_identity_key(url: str) -> str:
    """生成图片去重主键，规避 http/https 与尺寸后缀差异。"""
    value = _normalize_image_url(url)
    if not value:
        return ""
    value = value.split("?", 1)[0].split("#", 1)[0]
    value = re.sub(r"^https?://", "", value, flags=re.IGNORECASE)
    if "!" in value:
        value = value.split("!", 1)[0]
    return value


def _format_images_for_csv(images) -> str:
    """将图片列表序列化为 CSV 兼容的 JSON 字符串。"""
    if isinstance(images, list):
        normalized = []
        seen = set()
        for item in images:
            value = _normalize_image_url(item)
            key = _image_identity_key(value)
            if not value or not key or key in seen:
                continue
            seen.add(key)
            normalized.append(value)
        return json.dumps(normalized, ensure_ascii=False)

    if isinstance(images, str):
        text = images.strip()
        if text.startswith("[") and text.endswith("]"):
            return text
        value = _normalize_image_url(text)
        return json.dumps([value] if value else [], ensure_ascii=False)

    return json.dumps([], ensure_ascii=False)


# _http_post_json 和 _http_get_json 由 http_client 共享模块提供


def _is_xhs_short_link(url: str) -> bool:
    """判断是否为小红书短链接（xhslink.com）。"""
    try:
        parsed = urlparse(url.strip())
        return parsed.hostname in _XHS_SHORT_LINK_HOSTS
    except Exception:
        return False


def _resolve_xhs_short_link(url: str, timeout: int = 10) -> str:
    """解析小红书短链接，跟踪 HTTP 重定向获取最终的 xiaohongshu.com URL。

    如果解析失败或者不是短链接，返回原始 URL。
    """
    if not _is_xhs_short_link(url):
        return url
    try:
        # 使用移动端 UA 模拟，提高成功率
        req = Request(
            url.strip(),
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
                    "Version/17.0 Mobile/15E148 Safari/604.1"
                ),
            },
            method="GET",
        )
        with urlopen(req, timeout=timeout) as resp:
            final_url = resp.url or url
            if "xiaohongshu.com" in final_url:
                logger.info("短链解析成功: %s -> %s", url, final_url)
                return final_url
            # 有些场景 urlopen 不跟踪所有重定向，尝试从 HTML 中提取 meta refresh
            body = resp.read(4096).decode("utf-8", errors="ignore")
            import re as _re
            meta_match = _re.search(r'url=(https?://[^"\'>\s]+)', body, _re.IGNORECASE)
            if meta_match:
                resolved = meta_match.group(1)
                if "xiaohongshu.com" in resolved:
                    logger.info("短链 meta 解析成功: %s -> %s", url, resolved)
                    return resolved
            logger.warning("短链重定向未到小红书域: %s -> %s", url, final_url)
            return final_url
    except Exception as exc:
        logger.warning("短链解析失败(%s): %s, 将尝试在浏览器内打开原链接", url, exc)
        return url


def _resolve_target_urls(raw_urls: list[str]) -> list[str]:
    """批量解析目标 URL 列表，将短链接转换为实际小红书链接。"""
    resolved = []
    for u in raw_urls:
        resolved_url = _resolve_xhs_short_link(u)
        resolved.append(resolved_url)
    return resolved


def _bb_post(base_url: str, path: str, payload: dict) -> dict:
    """BitBrowser API 调用简化封装。"""
    return _http_post_json(f"{base_url.rstrip('/')}{path}", payload)


def _bb_resolve_profile_id(base_url: str, profile_id: str = "", profile_index: int = 1) -> str:
    """解析目标 BitBrowser 配置 ID。

    优先使用显式传入的 profile_id；否则按列表顺序选第 profile_index 个。
    """
    if profile_id.strip():
        return profile_id.strip()

    response = _bb_post(base_url, "/browser/list", {"page": 0, "pageSize": 100})
    if not response.get("success"):
        raise RuntimeError(response.get("msg") or "failed to list BitBrowser profiles")

    items = (response.get("data") or {}).get("list") or []
    usable = []
    for item in items:
        pid = str(item.get("id") or item.get("browserId") or "").strip()
        if pid:
            usable.append(pid)

    if not usable:
        raise RuntimeError("no usable BitBrowser profile found")

    try:
        idx = int(profile_index)
    except (TypeError, ValueError):
        idx = 1
    if idx <= 0:
        idx = 1
    if idx > len(usable):
        raise RuntimeError(f"profile_index={idx} out of range, only {len(usable)} profiles available")
    return usable[idx - 1]


def _extract_ws_url(open_response: dict) -> str:
    """从 /browser/open 返回中提取 Playwright 可用的 websocket 调试地址。"""
    data = open_response.get("data") or {}
    if not isinstance(data, dict):
        return ""

    ws = data.get("ws")
    candidates = []
    if isinstance(ws, str):
        candidates.append(ws)
    elif isinstance(ws, dict):
        for key in ("playwright", "puppeteer", "ws", "wsUrl"):
            value = ws.get(key)
            if isinstance(value, str):
                candidates.append(value)

    for key in ("wsUrl", "ws_url", "playwright", "puppeteer"):
        value = data.get(key)
        if isinstance(value, str):
            candidates.append(value)

    for c in candidates:
        v = c.strip()
        if v:
            return v

    return ""


def _bb_open_profile(base_url: str, profile_id: str) -> str:
    """打开 BitBrowser 配置并返回 CDP websocket 地址。"""
    response = _bb_post(base_url, "/browser/open", {"id": profile_id})
    if response.get("success"):
        ws_url = _extract_ws_url(response)
        if ws_url:
            return ws_url
        raise RuntimeError("BitBrowser did not return a usable ws debug URL")

    message = str(response.get("msg") or "failed to open BitBrowser profile")
    raise RuntimeError(message)


def _bb_close_profile(base_url: str, profile_id: str) -> None:
    """关闭 BitBrowser 配置窗口。"""
    response = _bb_post(base_url, "/browser/close", {"id": profile_id})
    if not response.get("success"):
        raise RuntimeError(response.get("msg") or "failed to close BitBrowser profile")





def _resolve_chrome_binary(chrome_binary: str = "") -> str:
    """解析 Chrome 可执行文件路径，优先使用显式传参。"""
    explicit = str(chrome_binary or "").strip()
    if explicit:
        expanded = str(Path(explicit).expanduser())
        if Path(expanded).exists():
            return expanded
        found = shutil.which(explicit)
        if found:
            return found
        raise RuntimeError(f"chrome binary not found: {explicit}")

    for candidate in CHROME_BINARY_CANDIDATES:
        candidate_path = Path(candidate)
        if candidate_path.exists():
            return str(candidate_path)
        found = shutil.which(candidate)
        if found:
            return found
    raise RuntimeError("chrome binary not found; install Google Chrome or pass --chrome-binary")


def _terminate_subprocess(proc: Optional[subprocess.Popen], force: bool = False) -> None:
    """结束本脚本拉起的 Chrome 子进程及其进程组。"""
    if proc is None or proc.poll() is not None:
        return
    pid = proc.pid
    try:
        pgid = os.getpgid(pid)
        os.killpg(pgid, 9 if force else 15)
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=3)
        except Exception:
            pass


def _list_chrome_debug_pids(debug_port: int, user_data_dir: Path) -> list[int]:
    """按调试端口查找 skill 管理的 Chrome 进程（不限 user-data-dir，兼容路径变更）。"""
    try:
        output = subprocess.check_output(
            ["ps", "ax", "-o", "pid=,command="],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return []

    port_flag = f"--remote-debugging-port={int(debug_port)}"
    pids: list[int] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or port_flag not in line:
            continue
        parts = line.split(None, 1)
        if not parts:
            continue
        try:
            pid = int(parts[0])
        except (TypeError, ValueError):
            continue
        if pid > 0 and pid not in pids:
            pids.append(pid)
    return pids


def _terminate_pid(pid: int, force: bool = False) -> None:
    """结束指定 PID 及其进程组；失败时静默跳过。"""
    if not isinstance(pid, int) or pid <= 0:
        return
    sig = 9 if force else 15
    try:
        pgid = os.getpgid(pid)
        os.killpg(pgid, sig)
    except Exception:
        try:
            os.kill(pid, sig)
        except Exception:
            return


def _terminate_pid_list(pids: list[int], force: bool = False) -> None:
    """结束一组 PID。"""
    for pid in pids or []:
        _terminate_pid(pid, force=force)


def _normalize_chrome_launch_error(detail: str, debug_port: int, user_data_dir: Path) -> str:
    """把 Chrome 启动异常转成稳定错误，便于机器人提示。"""
    text = str(detail or "").strip()
    lower = text.lower()
    if "processsingleton" in lower or "singleton" in lower or "user data directory is already in use" in lower:
        return f"chrome user data dir is locked by another chrome process: {user_data_dir}"
    if "address already in use" in lower or "port is already in use" in lower:
        return f"chrome debug port {debug_port} already in use"
    if text:
        return f"chrome failed to start: {text.splitlines()[0].strip()}"
    return f"chrome did not expose a usable CDP endpoint on port {debug_port}"


def _is_tcp_port_open(host: str, port: int, timeout: float = 0.3) -> bool:
    """检测本地 TCP 端口是否已被监听。"""
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _read_chrome_debug_ws_url(debug_port: int) -> str:
    """读取 Chrome DevTools 端点，返回 websocket 调试地址。"""
    payload = _http_get_json(f"http://{CHROME_DEBUG_HOST}:{int(debug_port)}/json/version", timeout=3)
    ws_url = str(payload.get("webSocketDebuggerUrl") or "").strip()
    if not ws_url:
        raise RuntimeError(f"chrome did not expose a usable CDP endpoint on port {debug_port}")
    return ws_url


def _launch_or_connect_chrome(chrome_user_data_dir: str, chrome_debug_port: int, chrome_binary: str = "", start_url: str = "") -> dict:
    """优先接管现有 Chrome 调试端点；未开启时自动尝试拉起带调试端口的 Chrome。"""
    user_data_dir = Path(chrome_user_data_dir or DEFAULT_CHROME_USER_DATA_DIR).expanduser().resolve()
    if user_data_dir.exists() and not user_data_dir.is_dir():
        raise RuntimeError(f"chrome user data dir is not a directory: {user_data_dir}")
    user_data_dir.mkdir(parents=True, exist_ok=True)
    debug_port = int(chrome_debug_port or CHROME_DEBUG_PORT)

    if _is_tcp_port_open(CHROME_DEBUG_HOST, debug_port):
        try:
            ws_url = _read_chrome_debug_ws_url(debug_port)
            return {
                "ws_url": ws_url,
                "process": None,
                "launched_by_task": False,
                "managed_pids": _list_chrome_debug_pids(debug_port, user_data_dir),
                "user_data_dir": str(user_data_dir),
                "browser_target": f"chrome_port_{debug_port}",
            }
        except Exception as exc:
            raise RuntimeError(f"chrome debug port {debug_port} is open but did not expose a usable CDP endpoint") from exc

    binary = _resolve_chrome_binary(chrome_binary)
    cmd = [
        binary,
        f"--remote-debugging-port={debug_port}",
        f"--user-data-dir={user_data_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-dev-shm-usage",
        start_url or DEFAULT_XHS_URL,
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )

    deadline = time.time() + CHROME_STARTUP_TIMEOUT_SEC
    while time.time() < deadline:
        if proc.poll() is not None:
            detail = ""
            try:
                _, detail = proc.communicate(timeout=1)
            except Exception:
                pass
            raise RuntimeError(_normalize_chrome_launch_error(detail, debug_port, user_data_dir))
        try:
            ws_url = _read_chrome_debug_ws_url(debug_port)
            return {
                "ws_url": ws_url,
                "process": proc,
                "launched_by_task": True,
                "managed_pids": [int(proc.pid)] if proc and proc.pid else [],
                "user_data_dir": str(user_data_dir),
                "browser_target": f"chrome_port_{debug_port}",
            }
        except Exception:
            time.sleep(0.35)

    _terminate_subprocess(proc, force=True)
    raise RuntimeError(f"chrome did not expose a usable CDP endpoint on port {debug_port}")


def _safe_profile_id(profile_id: str) -> str:
    """将 profile_id 转为文件名安全格式，用于输出 CSV 文件名。"""
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", (profile_id or "").strip()) or "default"


def _is_xhs_cookie_domain(domain: str) -> bool:
    """判断 cookie 域名是否属于小红书。"""
    return "xiaohongshu.com" in str(domain or "").strip().lower()


def _collect_xhs_cookies(cookies: list[dict], drop_expired: bool = False) -> list[dict]:
    """从 storage_state 的 cookie 列表中筛选小红书 cookie，并标准化 sameSite。"""
    now_ts = time.time()
    xhs_cookies = []

    for cookie in cookies or []:
        if not isinstance(cookie, dict):
            continue

        if not _is_xhs_cookie_domain(cookie.get("domain")):
            continue

        cookie_copy = dict(cookie)
        expires = cookie_copy.get("expires")
        if drop_expired and isinstance(expires, (int, float)) and expires > 0 and float(expires) < now_ts:
            continue

        same_site = str(cookie_copy.get("sameSite") or "").strip()
        if same_site not in {"Lax", "Strict", "None"}:
            cookie_copy["sameSite"] = "Lax"

        xhs_cookies.append(cookie_copy)

    return xhs_cookies


def _is_cookie_alive(cookie: dict, now_ts: float) -> bool:
    """判断单个 cookie 是否仍有效（会话 cookie 视为有效）。"""
    expires = cookie.get("expires")
    if not isinstance(expires, (int, float)):
        return True
    exp = float(expires)
    if exp <= 0:
        return True
    return exp > now_ts


def _inspect_xhs_cookie_state(context) -> dict:
    """检查当前 Playwright context 的小红书 cookie 健康度。"""
    try:
        state = context.storage_state()
    except Exception as exc:
        return {
            "ok": False,
            "error": f"storage_state failed: {exc}",
            "total_count": 0,
            "alive_count": 0,
            "expired_count": 0,
            "has_auth_cookie": False,
            "has_a1_cookie": False,
            "auth_cookie_min_ttl_sec": None,
            "alive_cookie_names": [],
        }

    now_ts = time.time()
    xhs_cookies = _collect_xhs_cookies(state.get("cookies") or [], drop_expired=False)

    alive_count = 0
    expired_count = 0
    alive_names = set()
    auth_ttls = []

    for cookie in xhs_cookies:
        name = str(cookie.get("name") or "").strip()
        if not name:
            continue

        if _is_cookie_alive(cookie, now_ts):
            alive_count += 1
            alive_names.add(name)

            if name in XHS_AUTH_COOKIE_NAMES:
                expires = cookie.get("expires")
                if isinstance(expires, (int, float)) and float(expires) > 0:
                    auth_ttls.append(int(float(expires) - now_ts))
        else:
            expired_count += 1

    return {
        "ok": True,
        "total_count": len(xhs_cookies),
        "alive_count": alive_count,
        "expired_count": expired_count,
        "has_auth_cookie": any(name in alive_names for name in XHS_AUTH_COOKIE_NAMES),
        "has_a1_cookie": "a1" in alive_names,
        "auth_cookie_min_ttl_sec": min(auth_ttls) if auth_ttls else None,
        "alive_cookie_names": sorted(alive_names),
    }


def _get_state_logged_in_flag(page) -> Optional[bool]:
    """从页面状态树读取登录标记；无法读取时返回 None。"""
    try:
        value = page.evaluate(
            """
            () => {
              const unwrap = (v) => {
                if (v === null || v === undefined) return v;
                if (typeof v !== "object") return v;
                if ("value" in v) return v.value;
                if ("_value" in v) return v._value;
                if ("_rawValue" in v) return v._rawValue;
                return v;
              };
              const state = window.__INITIAL_STATE__;
              if (!state || typeof state !== "object") return null;
              const user = unwrap(state.user);
              if (!user || typeof user !== "object") return null;
                const loggedIn = unwrap(user.loggedIn);
                if (typeof loggedIn === "boolean") return loggedIn;
                if (typeof loggedIn === "string") {
                  const text = loggedIn.trim().toLowerCase();
                  if (text === "true") return true;
                  if (text === "false") return false;
                }
              return null;
            }
            """
        )
    except Exception:
        return None

    if isinstance(value, bool):
        return value
    return None


def _evaluate_login_state(page, context) -> dict:
    """综合页面特征与 cookie 状态评估登录态。

    status 说明：
    - valid: 当前可用
    - risky: 仍可用，但存在失效风险（如关键 cookie 缺失/即将过期）
    - invalid: 已失效，需重新登录
    """
    page_login_required = _is_login_required(page)
    state_logged_in = _get_state_logged_in_flag(page)
    cookie_state = _inspect_xhs_cookie_state(context)

    status = "valid"
    reason = "ok"

    if state_logged_in is False:
        status = "invalid"
        reason = "state_logged_out"
    elif page_login_required:
        status = "invalid"
        reason = "page_login_required"
    elif not cookie_state.get("ok"):
        status = "risky"
        reason = "cookie_inspection_failed"
    elif int(cookie_state.get("alive_count", 0)) <= 0:
        status = "invalid"
        reason = "no_alive_xhs_cookie"
    elif not cookie_state.get("has_auth_cookie"):
        status = "risky"
        reason = "auth_cookie_missing"
    else:
        min_ttl = cookie_state.get("auth_cookie_min_ttl_sec")
        if isinstance(min_ttl, int) and min_ttl > 0 and min_ttl < 180:
            status = "risky"
            reason = "auth_cookie_will_expire_soon"

    return {
        "status": status,
        "reason": reason,
        "state_logged_in": state_logged_in,
        "page_login_required": page_login_required,
        "cookie_state": cookie_state,
        "login_required": status == "invalid",
    }


def _sanitize_cookie_for_bitbrowser(cookie: dict) -> Optional[dict]:
    """将 Playwright cookie 过滤为 BitBrowser API 可接受的字段格式。"""
    name = str(cookie.get("name") or "").strip()
    value = str(cookie.get("value") or "")
    domain = str(cookie.get("domain") or "").strip()
    if not name or not value or not domain:
        return None
    if not _is_xhs_cookie_domain(domain):
        return None

    c = {
        "name": name,
        "value": value,
        "domain": domain,
        "path": str(cookie.get("path") or "/").strip() or "/",
    }

    same_site = str(cookie.get("sameSite") or "").strip()
    if same_site in {"Lax", "Strict", "None"}:
        c["sameSite"] = same_site

    expires = cookie.get("expires")
    if isinstance(expires, (int, float)) and float(expires) > 0:
        c["expires"] = float(expires)

    if isinstance(cookie.get("httpOnly"), bool):
        c["httpOnly"] = cookie["httpOnly"]
    if isinstance(cookie.get("secure"), bool):
        c["secure"] = cookie["secure"]

    return c


def _sync_context_cookie_to_bitbrowser(context, base_url: str, profile_id: str) -> dict:
    """把当前 context 的小红书 cookie 同步回 BitBrowser。

    先尝试 /browser/cookies/set，失败后回退到 /browser/update/partial。
    """
    if not base_url or not profile_id:
        return {"ok": False, "error": "missing bitbrowser config"}

    try:
        state = context.storage_state()
    except Exception as exc:
        return {"ok": False, "error": f"storage_state failed: {exc}"}

    raw_xhs_cookies = _collect_xhs_cookies(state.get("cookies") or [], drop_expired=True)
    cookies = []
    for cookie in raw_xhs_cookies:
        normalized = _sanitize_cookie_for_bitbrowser(cookie)
        if normalized:
            cookies.append(normalized)

    if not cookies:
        return {"ok": False, "error": "no xiaohongshu cookies to sync"}

    try:
        response = _bb_post(
            base_url,
            "/browser/cookies/set",
            {"browserId": profile_id, "cookies": cookies},
        )
        if response.get("success"):
            return {"ok": True, "method": "/browser/cookies/set", "cookie_count": len(cookies)}
        error = response.get("msg") or "unknown error"
    except Exception as exc:
        error = str(exc)

    try:
        response = _bb_post(
            base_url,
            "/browser/update/partial",
            {
                "ids": [profile_id],
                "cookie": json.dumps(cookies, ensure_ascii=False),
                "syncCookies": True,
            },
        )
        if response.get("success"):
            return {"ok": True, "method": "/browser/update/partial", "cookie_count": len(cookies)}
        fallback_error = response.get("msg") or "unknown error"
    except Exception as exc:
        fallback_error = str(exc)

    return {
        "ok": False,
        "error": f"/browser/cookies/set failed: {error}; /browser/update/partial failed: {fallback_error}",
    }


def _pick_context_and_page(browser):
    """从 CDP 连接里选取最合适的页面对象。

    优先复用已打开的小红书页；若不存在则复用最后一个页签或新建页签。
    """
    contexts = list(browser.contexts)
    context = contexts[0] if contexts else browser.new_context()

    page = None
    for candidate in context.pages:
        try:
            url = (candidate.url or "").lower()
        except Exception:
            url = ""
        if "xiaohongshu.com" in url:
            page = candidate
            break

    if page is None:
        page = context.pages[-1] if context.pages else context.new_page()

    try:
        page.bring_to_front()
    except Exception:
        pass

    return page





def _notify_user(args: argparse.Namespace, text: str) -> None:
    """发送飞书文本通知。"""
    if not getattr(args, "notify_receive_id", None):
        return
    try:
        from notify import send_text
        send_text(args.notify_receive_id, text, id_type=getattr(args, "notify_id_type", "chat_id"),
                  app_id=getattr(args, "feishu_app_id", ""), app_secret=getattr(args, "feishu_app_secret", ""))
    except Exception as e:
        logger.warning("通知发送失败: %s", e)


def _notify_qr(args: argparse.Namespace, qr_path: str) -> None:
    """发送飞书二维码通知。"""
    if not getattr(args, "notify_receive_id", None):
        return
    try:
        from notify import send_qr
        send_qr(args.notify_receive_id, qr_path, id_type=getattr(args, "notify_id_type", "chat_id"),
                app_id=getattr(args, "feishu_app_id", ""), app_secret=getattr(args, "feishu_app_secret", ""))
    except Exception as e:
        logger.warning("二维码通知发送失败: %s", e)


def _load_scraped_titles() -> set[str]:
    """从 scraped_history.jsonl 加载已抓取笔记标题，用于跨次去重。"""
    titles: set[str] = set()
    if not HISTORY_FILE.is_file():
        return titles
    try:
        with HISTORY_FILE.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    t = str(obj.get("title") or "").strip()
                    if t:
                        titles.add(t)
                except Exception:
                    continue
    except Exception:
        pass
    return titles


def _append_scraped_history(notes: list[dict]) -> None:
    """将新抓取的笔记追加到 scraped_history.jsonl。"""
    if not notes:
        return
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        with HISTORY_FILE.open("a", encoding="utf-8") as f:
            for note in notes:
                title = str(note.get("title") or "").strip()
                if not title:
                    continue
                entry = {
                    "title": title,
                    "note_id": str(note.get("note_id") or ""),
                    "link": str(note.get("link") or ""),
                    "collect_time": str(note.get("collect_time") or ""),
                }
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass





def _find_best_qr_element(page):
    """在当前页面中找出最像登录二维码的元素（按尺寸与接近正方形评分）。"""
    selectors = [
        '[class*="qrcode"] canvas',
        '[class*="qrcode"] img',
        '[class*="qr-code"] canvas',
        '[class*="qr-code"] img',
        'img[src*="qrcode"]',
        'img[alt*="二维码"]',
        'canvas',
    ]

    best = None
    best_score = -1.0

    for selector in selectors:
        try:
            elements = page.query_selector_all(selector)
        except Exception:
            continue

        for element in elements:
            try:
                if not element.is_visible():
                    continue
                box = element.bounding_box()
            except Exception as exc:
                _raise_if_immediate_abort(exc)
                continue

            if not box:
                continue

            width = float(box.get("width") or 0)
            height = float(box.get("height") or 0)
            if width < 90 or height < 90:
                continue
            if width > 500 or height > 500:
                continue

            ratio_diff = abs(width - height)
            area = width * height
            score = area - ratio_diff * 100
            if score > best_score:
                best_score = score
                best = element

    return best


def _capture_qr_only(page) -> str:
    """仅截取二维码区域，返回截图路径；找不到二维码时返回空字符串。"""
    cleanup_qr_screenshots()

    qr_ele = _find_best_qr_element(page)
    if not qr_ele:
        return ""

    qr_ele.screenshot(path=str(QR_SCREENSHOT_PATH))
    return str(QR_SCREENSHOT_PATH)


def _is_login_required(page) -> bool:
    """基于 URL、二维码元素、弹窗文案与页面正文判断是否需要登录。"""
    try:
        url = (page.url or "").lower()
    except Exception:
        url = ""
    if "/login" in url or "signin" in url:
        return True

    qr_ele = _find_best_qr_element(page)
    if qr_ele:
        return True

    modal_selectors = [
        '[class*="login-modal"]',
        '[class*="login"][class*="modal"]',
        '[class*="modal"][class*="open"]',
    ]
    for selector in modal_selectors:
        try:
            nodes = page.query_selector_all(selector)
        except Exception:
            continue

        for node in nodes[:6]:
            try:
                if not node.is_visible():
                    continue
                text = (node.inner_text() or "").strip()
            except Exception as exc:
                _raise_if_immediate_abort(exc)
                continue
            if any(keyword in text for keyword in LOGIN_KEYWORDS):
                return True

    try:
        body = page.query_selector("body")
        text = (body.inner_text() or "") if body else ""
    except Exception:
        text = ""

    return any(keyword in text for keyword in LOGIN_KEYWORDS)


def _persist_login_state(context, profile_id: str, bitbrowser_base_url: str) -> dict:
    """持久化当前登录状态（本质是回写 cookie 到 BitBrowser）。"""
    sync_result = _sync_context_cookie_to_bitbrowser(context, bitbrowser_base_url, profile_id)
    return {
        "cookie_persist_mode": "bitbrowser",
        "bitbrowser_cookie_synced": bool(sync_result.get("ok")),
        "bitbrowser_cookie_sync_method": str(sync_result.get("method") or ""),
        "bitbrowser_cookie_count": int(sync_result.get("cookie_count", 0) or 0),
        "bitbrowser_cookie_sync_error": str(sync_result.get("error") or ""),
    }


def _persist_chrome_login_state(context, chrome_user_data_dir: str) -> dict:
    """Chrome 模式不需要额外回写 cookie，只补充登录态复用信息。"""
    cookies = []
    try:
        cookies = _collect_xhs_cookies(context.cookies(), drop_expired=True)
    except Exception:
        cookies = []
    return {
        "cookie_persist_mode": "chrome_profile",
        "chrome_profile_synced": True,
        "chrome_cookie_count": len(cookies),
        "chrome_user_data_dir": str(Path(chrome_user_data_dir).expanduser().resolve()),
    }


def _capture_login_qr_with_fallback(page) -> str:
    """尝试抓取登录二维码；首次失败时回退到 explore 页面再尝试一次。"""
    qr_path = _capture_qr_only(page)
    if qr_path:
        return qr_path

    try:
        page.goto(DEFAULT_XHS_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(1800)
    except Exception:
        return ""

    return _capture_qr_only(page)



def _wait_for_login_and_refresh_cookie(
    page,
    poll_interval_sec: float,
    wait_timeout_sec: int,
    persist_login_state: Optional[Callable[[], dict]] = None,
) -> dict:
    """轮询等待用户扫码登录，检测到恢复后执行对应浏览器的登录态持久化。"""
    start = time.monotonic()
    last_url = ""
    try:
        last_url = page.url or ""
    except Exception:
        last_url = ""

    # 连续确认次数，避免误判
    confirm_count = 0
    required_confirms = 2

    while True:
        if wait_timeout_sec > 0 and time.monotonic() - start > wait_timeout_sec:
            logger.warning("登录超时: %d 秒", wait_timeout_sec)
            return {
                "ok": False,
                "message": f"login timeout after {wait_timeout_sec} seconds",
                "last_url": last_url,
            }

        page.wait_for_timeout(max(300, int(poll_interval_sec * 1000)))

        try:
            current_url = page.url or ""
        except Exception:
            current_url = last_url

        jumped = bool(current_url and current_url != last_url)
        
        # 检查是否需要登录
        login_required = _is_login_required(page)
        
        if not login_required:
            confirm_count += 1
            # 需要连续确认多次，避免误判
            if confirm_count >= required_confirms:
                persist = persist_login_state() if callable(persist_login_state) else {}
                return {
                    "ok": True,
                    "jumped": jumped,
                    "from_url": last_url,
                    "to_url": current_url,
                    **persist,
                }
        else:
            confirm_count = 0  # 重置确认计数
        
        if jumped:
            # URL 跳转后继续观察，不立即返回
            last_url = current_url
            continue


def _now_str() -> str:
    """返回当前时间字符串，作为采集时间写入结果。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _parse_number(text: str) -> int:
    """解析互动数文本，支持 '1.2万' / '3千' / 普通数字。"""
    if text is None:
        return 0

    raw = str(text).strip().replace(",", "")
    if not raw:
        return 0

    try:
        if raw.endswith("万"):
            return int(float(raw[:-1]) * 10000)
        if raw.endswith("千"):
            return int(float(raw[:-1]) * 1000)
        return int(float(raw))
    except Exception:
        return 0


def _extract_note_id(value: str) -> str:
    """从链接或原始文本中提取笔记 ID。"""
    if not value:
        return ""

    text = str(value).strip()
    if not text:
        return ""

    match = re.search(r"/explore/([0-9a-zA-Z]+)", text)
    if match:
        note_id = match.group(1).strip()
        if len(note_id) >= 8:
            return note_id

    match = re.search(r"/user/profile/[^/?#]+/([0-9a-zA-Z]+)", text)
    if match:
        note_id = match.group(1).strip()
        if len(note_id) >= 8:
            return note_id

    try:
        parsed_path = urlparse(text).path
    except Exception:
        parsed_path = ""
    if parsed_path:
        if re.fullmatch(r"/user/profile/[^/?#]+/?", parsed_path):
            return ""
        last_seg = parsed_path.rstrip("/").split("/")[-1].strip()
        if re.fullmatch(r"[0-9a-zA-Z]{8,}", last_seg):
            return last_seg

    if re.fullmatch(r"[0-9a-zA-Z]{8,}", text):
        return text

    return ""


def _build_explore_link(note_id: str) -> str:
    """把笔记 ID 组装为标准 explore 链接。"""
    nid = _extract_note_id(note_id)
    return f"https://www.xiaohongshu.com/explore/{nid}" if nid else ""


def _normalize_explore_link(href: str) -> str:
    """归一化笔记链接，优先保留 xsec_token 并输出完整 explore URL。"""
    if not href:
        return ""
    value = str(href).strip()
    if not value:
        return ""
    if value.startswith("/"):
        value = f"https://www.xiaohongshu.com{value}"
    if not value.startswith("http"):
        return ""

    try:
        parsed = urlparse(value)
        query_pairs = parse_qsl(parsed.query, keep_blank_values=True)
    except Exception:
        parsed = None
        query_pairs = []

    if parsed:
        host = str(parsed.netloc or "").lower()
        if host and "xiaohongshu.com" not in host:
            return ""

    note_id = _extract_note_id(value)
    if not note_id:
        return ""

    keep_keys = {"xsec_token", "xsec_source"}
    kept = [(k, v) for k, v in query_pairs if k in keep_keys and v is not None]
    base = _build_explore_link(note_id)
    if not base:
        return ""
    if not kept:
        return base
    return f"{base}?{urlencode(kept)}"


def _normalize_tag(text: str) -> str:
    """标准化话题标签格式，保证以 # 开头。"""
    if not text:
        return ""
    clean = str(text).replace("[话题]", "")
    clean = re.sub(r"[\ufeff\u200b\u200c\u200d\u2060]+", "", clean)
    clean = clean.strip().lstrip("#").rstrip("# ,，。;；")
    if not clean:
        return ""
    return f"#{clean}"


def _extract_tags_from_text(text: str) -> list[str]:
    """从文本中提取 #标签，并去重。"""
    tags = []
    seen = set()
    for m in re.findall(r"#[^\s#]{1,30}", text or ""):
        tag = _normalize_tag(m)
        if tag and tag not in seen:
            seen.add(tag)
            tags.append(tag)
    return tags


def _strip_tags_from_text(text: str) -> str:
    """从正文中移除 hashtag 片段，正文为空也视为正常结果。"""
    value = str(text or "")
    if not value:
        return ""
    value = re.sub(r"[\ufeff\u200b\u200c\u200d\u2060]+", "", value)
    # 覆盖 #标签# / #标签[话题]# / ##标签[话题]# 这类小红书常见片段。
    cleaned = re.sub(r"#+[^#\s]{1,50}(?:\[话题\])?#", " ", value)
    cleaned = re.sub(r"#[^\s#]{1,50}", " ", cleaned)
    return cleaned


def _format_tags_for_csv(tags) -> str:
    """将标签序列化为去掉 # 的 JSON 数组，便于后续写入多选字段。"""
    normalized = []
    seen = set()
    for tag in tags or []:
        value = re.sub(r"[\ufeff\u200b\u200c\u200d\u2060]+", "", str(tag or ""))
        value = value.strip().lstrip("#").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        normalized.append(value)
    return json.dumps(normalized, ensure_ascii=False)


def _build_keyword_search_url(keyword: str) -> str:
    """构建小红书关键词搜索页链接。"""
    return f"https://www.xiaohongshu.com/search_result?keyword={quote(keyword)}&source=web_explore_feed"


def _extract_card_likes(text: str) -> Optional[int]:
    """从主页卡片文案中提取点赞数，提取失败返回 None。"""
    raw = str(text or "")
    if not raw.strip():
        return None

    compact = raw.replace(",", "").replace(" ", "")
    m = re.search(r"(?:赞|点赞)[:：]?\s*(\d+(?:\.\d+)?)(万|千)?", compact)
    if m:
        return _parse_number(f"{m.group(1)}{m.group(2) or ''}")

    m = re.search(r"(\d+(?:\.\d+)?)(万|千)?(?:赞|点赞)", compact)
    if m:
        return _parse_number(f"{m.group(1)}{m.group(2) or ''}")

    # 兜底策略：仅当“独立纯数字行”唯一时才当作点赞，避免把标题里的数字误判为点赞。
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    numeric_lines = []
    for line in lines:
        normalized = line.replace(",", "").replace(" ", "")
        if re.fullmatch(r"\d+(?:\.\d+)?(?:万|千)?", normalized):
            numeric_lines.append(normalized)
    if len(numeric_lines) == 1:
        return _parse_number(numeric_lines[0])
    return None


def _collect_profile_card_candidates(page, target_count: int = 0, max_scroll: int = 20) -> list[dict]:
    """收集主页卡片候选，包含链接与卡片点赞数（可为空）。"""
    candidates = []
    by_note_id = {}
    need_count = max(int(target_count), 1) if int(target_count) > 0 else 0
    idle_rounds = 0

    card_selectors = [
        "section.note-item",
        '[class*="note-item"]',
        '[class*="note-card"]',
        '[class*="feed-item"]',
    ]

    for _ in range(max_scroll):
        before_count = len(candidates)
        cards = []
        for selector in card_selectors:
            try:
                found = page.query_selector_all(selector)
            except Exception as exc:
                _raise_if_immediate_abort(exc)
                found = []
            if found:
                cards = found
                break

        for card in cards[:500]:
            href_candidates = []
            try:
                href = card.get_attribute("href") or ""
            except Exception:
                href = ""
            if href:
                href_candidates.append(href)

            try:
                anchors = card.query_selector_all('a[href*="/explore/"], a[href*="/user/profile/"]')
            except Exception:
                anchors = []
            for anchor in anchors[:12]:
                try:
                    ahref = anchor.get_attribute("href") or ""
                except Exception:
                    ahref = ""
                if ahref:
                    href_candidates.append(ahref)

            selected_link = ""
            selected_note_id = ""
            for href in href_candidates:
                normalized = _normalize_explore_link(href)
                if not normalized:
                    continue
                note_id = _extract_note_id(normalized)
                if not note_id:
                    continue
                selected_link = normalized
                selected_note_id = note_id
                break

            if not selected_note_id:
                continue

            try:
                card_text = card.inner_text() or ""
            except Exception:
                card_text = ""
            card_likes = _extract_card_likes(card_text)

            previous = by_note_id.get(selected_note_id)
            if not previous:
                row = {"note_id": selected_note_id, "link": selected_link, "card_likes": card_likes}
                by_note_id[selected_note_id] = row
                candidates.append(row)
                continue

            # 优先保留带 token 的链接；点赞数以可解析值覆盖空值。
            if "xsec_token=" not in str(previous.get("link") or "") and "xsec_token=" in selected_link:
                previous["link"] = selected_link
            if previous.get("card_likes") is None and card_likes is not None:
                previous["card_likes"] = card_likes

        if need_count > 0 and len(candidates) >= need_count:
            break

        if len(candidates) == before_count:
            idle_rounds += 1
        else:
            idle_rounds = 0

        if need_count == 0 and idle_rounds >= 5:
            break

        try:
            viewport = page.evaluate(
                """
                () => ({
                  y: Math.max(0, Number(window.scrollY || 0)),
                  h: Math.max(400, Number(window.innerHeight || 800)),
                  total: Math.max(0, Number(document.body?.scrollHeight || 0)),
                })
                """
            )
        except Exception:
            viewport = {}

        try:
            start_y = int(viewport.get("y", 0) or 0)
            page_h = int(viewport.get("h", 800) or 800)
            total_h = int(viewport.get("total", start_y + page_h) or (start_y + page_h))
            step = random.randint(max(240, int(page_h * 0.45)), max(360, int(page_h * 0.95)))
            target_y = min(total_h, start_y + step)
            chunks = random.randint(2, 4)
            for idx in range(1, chunks + 1):
                y = start_y + int((target_y - start_y) * idx / chunks)
                page.evaluate("v => window.scrollTo(0, v)", y)
                page.wait_for_timeout(random.randint(130, 280))
            page.wait_for_timeout(random.randint(700, 1400))
        except Exception:
            pass

    return candidates


def _extract_profile_card_meta(card) -> dict:
    """从主页卡片元素提取 note_id / link / card_likes。"""
    href_candidates = []
    try:
        href = card.get_attribute("href") or ""
    except Exception:
        href = ""
    if href:
        href_candidates.append(href)

    try:
        anchors = card.query_selector_all('a[href*="/explore/"], a[href*="/user/profile/"]')
    except Exception:
        anchors = []
    for anchor in anchors[:12]:
        try:
            ahref = anchor.get_attribute("href") or ""
        except Exception:
            ahref = ""
        if ahref:
            href_candidates.append(ahref)

    selected_link = ""
    selected_note_id = ""
    for href in href_candidates:
        normalized = _normalize_explore_link(href)
        if not normalized:
            continue
        note_id = _extract_note_id(normalized)
        if not note_id:
            continue
        selected_link = normalized
        selected_note_id = note_id
        break

    if not selected_note_id:
        return {}

    try:
        card_text = card.inner_text() or ""
    except Exception:
        card_text = ""

    card_title = ""
    try:
        # 尝试通过特定选择器精确提取卡片标题
        title_el = card.query_selector('.title, [class*="title"], a.title')
        if title_el:
            card_title = (title_el.inner_text() or "").strip()
        else:
            # 备用方案：卡片首行往往是标题
            first_line = card_text.strip().split('\n')[0].strip() if card_text else ""
            if first_line and len(first_line) > 2:
                card_title = first_line
    except Exception:
        pass

    return {
        "note_id": selected_note_id,
        "link": selected_link,
        "card_likes": _extract_card_likes(card_text),
        "card_title": card_title,
    }


def _human_like_scroll_step(page) -> None:
    """执行一次较自然的向下滚动。"""
    try:
        viewport = page.evaluate(
            """
            () => ({
              y: Math.max(0, Number(window.scrollY || 0)),
              h: Math.max(400, Number(window.innerHeight || 800)),
              total: Math.max(0, Number(document.body?.scrollHeight || 0)),
            })
            """
        )
    except Exception:
        viewport = {}

    try:
        start_y = int(viewport.get("y", 0) or 0)
        page_h = int(viewport.get("h", 800) or 800)
        total_h = int(viewport.get("total", start_y + page_h) or (start_y + page_h))
        step = random.randint(max(240, int(page_h * 0.45)), max(360, int(page_h * 0.95)))
        target_y = min(total_h, start_y + step)
        chunks = random.randint(2, 4)
        for idx in range(1, chunks + 1):
            y = start_y + int((target_y - start_y) * idx / chunks)
            page.evaluate("v => window.scrollTo(0, v)", y)
            page.wait_for_timeout(random.randint(130, 280))
        page.wait_for_timeout(random.randint(700, 1400))
    except Exception as exc:
        _raise_if_immediate_abort(exc)
        pass


def _open_note_from_profile_card(home_page, context, card):
    """点击主页卡片打开笔记，返回可提取详情的 page。"""
    try:
        card.scroll_into_view_if_needed()
        home_page.wait_for_timeout(random.randint(120, 260))
    except Exception as exc:
        _raise_if_immediate_abort(exc)
        pass

    pages_before = list(context.pages)
    clicked = False

    click_selectors = [
        "a.cover",
        'a[href*="/explore/"]',
        'a[href*="/user/profile/"]',
        "a[target='_self']",
    ]
    for selector in click_selectors:
        try:
            anchors = card.query_selector_all(selector)
        except Exception as exc:
            _raise_if_immediate_abort(exc)
            anchors = []
        for anchor in anchors[:5]:
            try:
                if not anchor.is_visible():
                    continue
                anchor.click(timeout=2500)
                clicked = True
                break
            except Exception as exc:
                _raise_if_immediate_abort(exc)
                continue
        if clicked:
            break

    if not clicked:
        try:
            card.click(timeout=2500)
            clicked = True
        except Exception as exc:
            _raise_if_immediate_abort(exc)
            clicked = False

    if not clicked:
        return None

    home_page.wait_for_timeout(random.randint(900, 1700))

    pages_after = list(context.pages)
    new_pages = [p for p in pages_after if p not in pages_before]
    if new_pages:
        detail_page = new_pages[-1]
        try:
            detail_page.bring_to_front()
        except Exception as exc:
            _raise_if_immediate_abort(exc)
            pass
        detail_page.wait_for_timeout(random.randint(500, 1000))
        return detail_page

    return home_page


def _close_note_view(home_page, detail_page, list_url: str) -> None:
    """关闭笔记弹层并回到列表页（支持主页/关键词搜索页）。"""
    if detail_page is not home_page:
        try:
            detail_page.close()
        except Exception as exc:
            _raise_if_immediate_abort(exc)
            pass
        try:
            home_page.bring_to_front()
        except Exception as exc:
            _raise_if_immediate_abort(exc)
            pass
        home_page.wait_for_timeout(random.randint(260, 620))
        return

    # 同页弹层优先尝试关闭按钮/Escape，失败则回退。
    try:
        home_page.keyboard.press("Escape")
        home_page.wait_for_timeout(random.randint(220, 520))
    except Exception as exc:
        _raise_if_immediate_abort(exc)
        pass

    close_selectors = [
        '[class*="close"]',
        '[class*="modal"] [class*="close"]',
        'button[aria-label*="关闭"]',
        'button[aria-label*="close"]',
    ]
    for selector in close_selectors:
        try:
            nodes = home_page.query_selector_all(selector)
        except Exception as exc:
            _raise_if_immediate_abort(exc)
            nodes = []
        clicked = False
        for node in nodes[:6]:
            try:
                if not node.is_visible():
                    continue
                node.click(timeout=1200)
                clicked = True
                break
            except Exception:
                continue
        if clicked:
            home_page.wait_for_timeout(random.randint(220, 480))
            break

    target_url = str(list_url or "").lower()
    try:
        current_url = (home_page.url or "").lower()
    except Exception:
        current_url = ""
    target_base = target_url.split("?", 1)[0]
    on_target_list = False
    if "/user/profile/" in target_url:
        on_target_list = "/user/profile/" in current_url
    elif "/search_result" in target_url:
        on_target_list = "/search_result" in current_url
    elif target_base:
        on_target_list = target_base in current_url

    if not on_target_list:
        try:
            home_page.go_back(wait_until="domcontentloaded", timeout=60000)
            home_page.wait_for_timeout(random.randint(800, 1500))
        except Exception as exc:
            _raise_if_immediate_abort(exc)
            pass

    try:
        current_url = (home_page.url or "").lower()
    except Exception:
        current_url = ""
    if target_base and target_base not in current_url and list_url:
        try:
            home_page.goto(list_url, wait_until="domcontentloaded", timeout=60000)
            home_page.wait_for_timeout(random.randint(900, 1600))
        except Exception as exc:
            _raise_if_immediate_abort(exc)
            pass


def _scrape_cards_by_click(
    page,
    context,
    list_url: str,
    note_count: int,
    min_likes: int,
    min_comments: int,
    min_collects: int,
    required_tags: list[str],
    history_titles: Optional[set[str]] = None,
) -> dict:
    """列表页模式：在当前页面点击卡片抓取（主页/关键词搜索通用）。"""
    rows = []
    seen_note_ids = set()
    clicked_count = 0
    filtered_out_count = 0
    prefilter_out_count = 0
    dedup_skip_count = 0
    _history = history_titles or set()

    has_likes_prefilter = int(min_likes) > 0

    idle_rounds = 0
    max_rounds = 55

    card_selectors = [
        "section.note-item",
        '[class*="note-item"]',
        '[class*="note-card"]',
        '[class*="feed-item"]',
    ]

    for _ in range(max_rounds):
        before_seen = len(seen_note_ids)
        cards = []
        for selector in card_selectors:
            try:
                found = page.query_selector_all(selector)
            except Exception:
                found = []
            if found:
                cards = found
                break

        for card in cards[:500]:
            meta = _extract_profile_card_meta(card)
            note_id = str(meta.get("note_id") or "").strip()
            if not note_id or note_id in seen_note_ids:
                continue
            seen_note_ids.add(note_id)

            card_title = meta.get("card_title")
            if card_title and card_title in _history:
                dedup_skip_count += 1
                continue

            card_likes = meta.get("card_likes")
            if has_likes_prefilter:
                # 若卡片上没有点赞数字（None，即 0 赞），或提取到的点赞数未达阈值，则跳过
                likes_val = int(card_likes) if card_likes is not None else 0
                if likes_val < int(min_likes):
                    prefilter_out_count += 1
                    continue

            detail_page = _open_note_from_profile_card(page, context, card)
            if detail_page is None:
                continue

            clicked_count += 1
            note = _extract_note_detail_from_current_page(detail_page, str(meta.get("link") or ""))
            if note.get("login_required"):
                _close_note_view(page, detail_page, list_url)
                return {"ok": False, "login_required": True, "message": "login state lost while scraping"}

            note_title = str(note.get("title") or "").strip()
            if note_title and note_title in _history:
                dedup_skip_count += 1
                _close_note_view(page, detail_page, list_url)
                continue

            if not _passes_filters(note, min_likes, min_comments, min_collects, required_tags):
                filtered_out_count += 1
                _close_note_view(page, detail_page, list_url)
                continue

            rows.append(note)
            _close_note_view(page, detail_page, list_url)

            # ---- 拟人化：每条笔记间随机停顿 ----
            page.wait_for_timeout(random.randint(1500, 4000))
            # 每隔随机 5-8 条，做一次更长的"阅读休息"
            if clicked_count > 0 and clicked_count % random.randint(5, 8) == 0:
                long_pause = random.randint(5000, 12000)
                logger.debug("阅读休息 %.1fs", long_pause / 1000)
                page.wait_for_timeout(long_pause)

            if len(rows) >= int(note_count):
                return {
                    "ok": True,
                    "rows": rows,
                    "scanned_count": len(seen_note_ids),
                    "clicked_count": clicked_count,
                    "filtered_out_count": filtered_out_count,
                    "prefilter_out_count": prefilter_out_count,
                    "dedup_skip_count": dedup_skip_count,
                    "prefilter_mode": "card_likes" if has_likes_prefilter else "",
                    "completion_reason": "reached_filter_target",
                    "exhausted_all_notes": False,
                }

        if len(seen_note_ids) == before_seen:
            idle_rounds += 1
        else:
            idle_rounds = 0

        if idle_rounds >= 5:
            break

        _human_like_scroll_step(page)

    return {
        "ok": True,
        "rows": rows,
        "scanned_count": len(seen_note_ids),
        "clicked_count": clicked_count,
        "filtered_out_count": filtered_out_count,
        "prefilter_out_count": prefilter_out_count,
        "dedup_skip_count": dedup_skip_count,
        "prefilter_mode": "card_likes" if has_likes_prefilter else "",
        "completion_reason": "all_notes_visited",
        "exhausted_all_notes": True,
    }


def _pick_longest_text(texts: list[str], min_len: int = 0) -> str:
    """从候选文本中选最长值，减少误抓短噪声。"""
    best = ""
    for text in texts:
        t = re.sub(r"\s+", " ", str(text or "")).strip()
        if len(t) > len(best):
            best = t
    return best if len(best) >= min_len else ""


def _extract_publish_time(text: str) -> str:
    """从页面文本中提取发布时间（绝对/相对时间都支持）。"""
    patterns = [
        r"\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}(?:\s+\d{1,2}:\d{1,2}(?::\d{1,2})?)?",
        r"\d{1,2}[-/.月]\d{1,2}(?:\s+\d{1,2}:\d{1,2})?",
        r"\d+\s*(?:分钟前|小时前|天前)",
        r"昨天(?:\s+\d{1,2}:\d{1,2})?",
    ]
    source = str(text or "")
    for p in patterns:
        m = re.search(p, source)
        if m:
            return m.group(0)
    return ""


def _extract_interact_counts(text: str) -> tuple[int, int, int]:
    """从文本中解析点赞、收藏、评论计数。"""
    compact = str(text or "").replace(",", "")

    def find_count(suffix: str) -> int:
        m = re.search(rf"(\d+(?:\.\d+)?)(万|千)?\s*{suffix}", compact)
        if not m:
            return 0
        return _parse_number(f"{m.group(1)}{m.group(2) or ''}")

    likes = find_count("(?:赞|点赞)")
    collects = find_count("收藏")
    comments = find_count("评论")
    return likes, collects, comments


def _format_publish_time(raw) -> str:
    """格式化发布时间（支持时间戳和原始文本）。"""
    if raw is None:
        return ""

    if isinstance(raw, (int, float)):
        ts = float(raw)
    else:
        text = str(raw).strip()
        if not text:
            return ""
        if not re.fullmatch(r"\d{10,13}", text):
            return text
        ts = float(text)

    if ts > 1e12:
        ts = ts / 1000.0
    if ts < 1e9:
        return str(raw)

    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(raw)


def _normalize_note_content(text: str) -> str:
    """清洗正文，去除明显噪声并去重相邻重复行。"""
    if not text:
        return ""

    lines = []
    for raw in str(text).replace("\r", "\n").split("\n"):
        line = re.sub(r"\s+", " ", _strip_tags_from_text(raw)).strip()
        if not line:
            continue
        if any(noise in line for noise in NOTE_CONTENT_NOISE):
            continue
        lines.append(line)

    compact = []
    for line in lines:
        if compact and compact[-1] == line:
            continue
        compact.append(line)

    return "\n".join(compact)[:MAX_NOTE_CONTENT_LEN]


def _extract_detail_from_live_state(page, note_url: str) -> dict:
    """优先从 window.__INITIAL_STATE__ 提取结构化笔记字段。"""
    target_note_id = _extract_note_id(note_url)

    try:
        raw = page.evaluate(
            """
            (targetNoteId) => {
              const out = {
                title: "",
                author: "",
                content: "",
                tags: [],
                likes: 0,
                collect_count: 0,
                comment_count: 0,
                images: [],
                note_id: "",
                publish_time: "",
              };

              const unwrap = (obj) => {
                if (!obj || typeof obj !== "object") return obj;
                if (obj._value && typeof obj._value === "object") return obj._value;
                if (obj._rawValue && typeof obj._rawValue === "object") return obj._rawValue;
                return obj;
              };

              const state = window.__INITIAL_STATE__;
              if (!state || typeof state !== "object") return out;

              const noteStore = unwrap(state.note);
              if (!noteStore || typeof noteStore !== "object") return out;

              const noteDetailMap = unwrap(noteStore.noteDetailMap);
              let mapEntry = null;
              if (noteDetailMap && typeof noteDetailMap === "object") {
                if (targetNoteId && noteDetailMap[targetNoteId]) {
                  mapEntry = noteDetailMap[targetNoteId];
                } else {
                  const keys = Object.keys(noteDetailMap);
                  if (keys.length === 1) mapEntry = noteDetailMap[keys[0]];
                }
              }

              mapEntry = unwrap(mapEntry);
              let noteObj = mapEntry && typeof mapEntry === "object" && mapEntry.note ? mapEntry.note : mapEntry;
              noteObj = unwrap(noteObj);

              if (!noteObj || typeof noteObj !== "object") {
                const fallbackCurrent = unwrap(noteStore.currentNote);
                if (fallbackCurrent && typeof fallbackCurrent === "object") noteObj = fallbackCurrent;
              }

              if (!noteObj || typeof noteObj !== "object") return out;

              const interactInfo = unwrap(noteObj.interactInfo) || {};
              const user = unwrap(noteObj.user) || {};

              out.title = String(noteObj.title || "");
              out.author = String(user.nickname || noteObj.nickname || noteObj.author || "");
              out.content = String(noteObj.desc || noteObj.content || noteObj.noteDesc || "");
              out.likes = noteObj.likedCount ?? noteObj.likes ?? interactInfo.likedCount ?? 0;
              out.collect_count = noteObj.collectedCount ?? noteObj.collectCount ?? interactInfo.collectedCount ?? 0;
              out.comment_count = noteObj.commentCount ?? interactInfo.commentCount ?? 0;
              out.note_id = String(noteObj.noteId || noteObj.id || targetNoteId || "");
              out.publish_time = noteObj.time ?? noteObj.publishTime ?? noteObj.createTime ?? noteObj.lastUpdateTime ?? "";

              const tags = [];
              const pickTagText = (item) => item?.name || item?.tagName || item?.topicName || item?.title || item?.text || "";
              for (const listName of ["tagList", "tags", "topicList"]) {
                const values = Array.isArray(noteObj[listName]) ? noteObj[listName] : [];
                for (const item of values) {
                  if (typeof item === "string") tags.push(item);
                  else if (item && typeof item === "object") tags.push(pickTagText(item));
                }
              }
              out.tags = tags.filter(Boolean).slice(0, 60);

              const images = [];
              const seenImages = new Set();
              const pushUrl = (value) => {
                const text = String(value || "").trim();
                if (!text) return;
                if (seenImages.has(text)) return;
                seenImages.add(text);
                images.push(text);
              };
              const collectObjectUrls = (obj) => {
                if (!obj || typeof obj !== "object") return;
                const keys = [
                  "url",
                  "urlDefault",
                  "urlPre",
                  "urlDefaultPre",
                  "urlLarge",
                  "urlOrigin",
                  "originUrl",
                  "originalUrl",
                  "masterUrl",
                  "imageUrl",
                  "src",
                ];
                for (const key of keys) {
                  const value = obj[key];
                  if (typeof value === "string") pushUrl(value);
                }
              };
              for (const listName of ["imageList", "images"]) {
                const values = Array.isArray(noteObj[listName]) ? noteObj[listName] : [];
                for (const item of values) {
                  if (typeof item === "string") {
                    pushUrl(item);
                  } else if (item && typeof item === "object") {
                    collectObjectUrls(item);
                    for (const nestedName of ["infoList", "urlList", "urlInfoList", "stream"]) {
                      const nested = item[nestedName];
                      if (Array.isArray(nested)) {
                        for (const entry of nested) {
                          if (typeof entry === "string") pushUrl(entry);
                          else collectObjectUrls(entry);
                        }
                      } else if (nested && typeof nested === "object") {
                        collectObjectUrls(nested);
                      }
                    }
                  }
                }
              }
              out.images = images.filter(Boolean);

              return out;
            }
            """,
            target_note_id,
        )
    except Exception:
        return {}

    if not isinstance(raw, dict):
        return {}

    tags = []
    seen_tags = set()
    for tag in raw.get("tags") or []:
        normalized = _normalize_tag(tag)
        if not normalized or normalized in seen_tags:
            continue
        seen_tags.add(normalized)
        tags.append(normalized)

    images = []
    seen_images = set()
    for image in raw.get("images") or []:
        value = _normalize_image_url(image)
        key = _image_identity_key(value)
        if not value or not key:
            continue
        if key in seen_images:
            continue
        seen_images.add(key)
        images.append(value)

    resolved_note_id = _extract_note_id(raw.get("note_id") or target_note_id or note_url)
    try:
        current_url = page.url or ""
    except Exception:
        current_url = note_url
    link = (
        _normalize_explore_link(current_url)
        or _normalize_explore_link(note_url)
        or _build_explore_link(resolved_note_id)
    )

    return {
        "title": str(raw.get("title") or "").strip(),
        "author": str(raw.get("author") or "").strip(),
        "content": _normalize_note_content(raw.get("content") or ""),
        "tags": tags[:30],
        "likes": _parse_number(str(raw.get("likes") or 0)),
        "collect_count": _parse_number(str(raw.get("collect_count") or 0)),
        "comment_count": _parse_number(str(raw.get("comment_count") or 0)),
        "images": images,
        "link": link,
        "publish_time": _format_publish_time(raw.get("publish_time")),
    }


def _extract_note_detail_from_current_page(page, note_url: str = "") -> dict:
    """从当前已打开的笔记页面/弹层提取结构化字段。"""
    if _is_login_required(page):
        return {"login_required": True}

    state_detail = _extract_detail_from_live_state(page, note_url)

    # DOM 作为兜底，仅补齐状态数据缺失字段。
    title_candidates = []
    author_candidates = []
    content_candidates = []
    dom_tags = []
    dom_tag_seen = set()
    dom_images = []
    dom_image_seen = set()

    title_selectors = [
        "h1",
        '[class*="title"]',
    ]
    author_selectors = [
        '[class*="author"] [class*="name"]',
        '[class*="user"] [class*="name"]',
        '[class*="author"]',
        '[class*="nickname"]',
    ]
    content_selectors = [
        "article",
        '[class*="desc"]',
        '[class*="note-content"]',
        '[class*="content"]',
    ]
    tag_selectors = [
        '[class*="tag"]',
        '[class*="topic"] a',
        'a[href*="search_result"]',
    ]

    for selector in title_selectors:
        try:
            elements = page.query_selector_all(selector)
        except Exception:
            continue
        for element in elements[:8]:
            try:
                if element.is_visible():
                    title_candidates.append(element.inner_text() or "")
            except Exception:
                continue

    for selector in author_selectors:
        try:
            elements = page.query_selector_all(selector)
        except Exception:
            continue
        for element in elements[:12]:
            try:
                if element.is_visible():
                    author_candidates.append(element.inner_text() or "")
            except Exception:
                continue

    for selector in content_selectors:
        try:
            elements = page.query_selector_all(selector)
        except Exception:
            continue
        for element in elements[:8]:
            try:
                if element.is_visible():
                    content_candidates.append(element.inner_text() or "")
            except Exception:
                continue

    # 先从显式标签区域抓 tag，再回退到正文提取 hashtag。
    for selector in tag_selectors:
        try:
            elements = page.query_selector_all(selector)
        except Exception:
            continue
        for element in elements[:60]:
            try:
                if not element.is_visible():
                    continue
                text = (element.inner_text() or "").strip()
            except Exception:
                continue
            for t in _extract_tags_from_text(text):
                if t not in dom_tag_seen:
                    dom_tag_seen.add(t)
                    dom_tags.append(t)

    # 仅作为状态图缺失时的兜底图片提取。
    try:
        imgs = page.query_selector_all("img")
    except Exception:
        imgs = []
    for img in imgs[:120]:
        src_candidates = []
        for attr in ("src", "data-src", "data-origin", "data-original", "data-url"):
            try:
                value = img.get_attribute(attr) or ""
            except Exception:
                value = ""
            if value:
                src_candidates.append(value)

        for raw_src in src_candidates:
            src = _normalize_image_url(raw_src)
            if not src:
                continue
            if "avatar" in src or "icon" in src or "emoji" in src:
                continue
            if "/comment/" in src:
                continue
            if "/fe-platform/" in src:
                continue
            if "xhscdn.com" not in src and "xiaohongshu.com" not in src:
                continue
            src_key = _image_identity_key(src)
            if not src_key:
                continue
            if src_key in dom_image_seen:
                continue
            dom_image_seen.add(src_key)
            dom_images.append(src)

    body_text = ""
    try:
        body = page.query_selector("body")
        body_text = (body.inner_text() or "") if body else ""
    except Exception:
        body_text = ""

    for t in _extract_tags_from_text(body_text):
        if t not in dom_tag_seen:
            dom_tag_seen.add(t)
            dom_tags.append(t)

    likes = int(state_detail.get("likes", 0) or 0)
    collects = int(state_detail.get("collect_count", 0) or 0)
    comments = int(state_detail.get("comment_count", 0) or 0)

    if likes <= 0 or collects <= 0 or comments <= 0:
        parsed_likes, parsed_collects, parsed_comments = _extract_interact_counts(body_text)
        if likes <= 0:
            likes = parsed_likes
        if collects <= 0:
            collects = parsed_collects
        if comments <= 0:
            comments = parsed_comments

    title = str(state_detail.get("title") or "").strip() or _pick_longest_text(title_candidates, min_len=2)
    author = str(state_detail.get("author") or "").strip() or _pick_longest_text(author_candidates, min_len=1)
    content = (
        str(state_detail.get("content") or "").strip()
        or _normalize_note_content(_pick_longest_text(content_candidates, min_len=5))
    )
    publish_time = str(state_detail.get("publish_time") or "").strip() or _extract_publish_time(body_text)

    tags = []
    tag_seen = set()
    for t in state_detail.get("tags") or []:
        nt = _normalize_tag(t)
        if nt and nt not in tag_seen:
            tag_seen.add(nt)
            tags.append(nt)
    for t in dom_tags:
        nt = _normalize_tag(t)
        if nt and nt not in tag_seen:
            tag_seen.add(nt)
            tags.append(nt)

    images = []
    image_seen = set()
    for src in state_detail.get("images") or []:
        value = _normalize_image_url(src)
        key = _image_identity_key(value)
        if value and key and key not in image_seen:
            image_seen.add(key)
            images.append(value)
    if not images:
        for src in dom_images:
            value = _normalize_image_url(src)
            key = _image_identity_key(value)
            if value and key and key not in image_seen:
                image_seen.add(key)
                images.append(value)

    try:
        current_url = page.url or ""
    except Exception:
        current_url = note_url
    link = (
        state_detail.get("link")
        or _normalize_explore_link(current_url)
        or _normalize_explore_link(note_url)
        or note_url
    )

    return {
        "title": title,
        "author": author,
        "content": _normalize_note_content(content),
        "tags": tags[:20],
        "likes": likes,
        "collect_count": collects,
        "comment_count": comments,
        "images": images,
        "link": link,
        "publish_time": publish_time,
        "collect_time": _now_str(),
    }


def _parse_required_tags(value: str) -> list[str]:
    """解析命令行标签过滤参数，支持空格/逗号分隔。"""
    if not value:
        return []
    pieces = re.split(r"[,\s，]+", value.strip())
    tags = []
    seen = set()
    for p in pieces:
        t = p.strip().lstrip("#")
        if not t:
            continue
        key = t.lower()
        if key in seen:
            continue
        seen.add(key)
        tags.append(t)
    return tags


def _match_tag_combo(note: dict, required_tags: list[str]) -> bool:
    """校验笔记是否命中“标签组合”要求。"""
    if not required_tags:
        return True

    tags = [str(t).strip().lstrip("#").lower() for t in note.get("tags", [])]
    text = " ".join(
        [
            str(note.get("title") or ""),
            str(note.get("content") or ""),
            " ".join(str(t) for t in note.get("tags", [])),
        ]
    ).lower()
    for required in required_tags:
        token = required.strip().lstrip("#").lower()
        if not token:
            continue
        hit_in_tags = any(token in tag for tag in tags)
        hit_in_text = token in text
        if not hit_in_tags and not hit_in_text:
            return False
    return True


def _passes_filters(
    note: dict,
    min_likes: int,
    min_comments: int,
    min_collects: int,
    required_tags: list[str],
) -> bool:
    """应用互动阈值和标签组合过滤条件。"""
    if int(note.get("likes", 0)) < int(min_likes):
        return False
    if int(note.get("comment_count", 0)) < int(min_comments):
        return False
    if int(note.get("collect_count", 0)) < int(min_collects):
        return False
    if not _match_tag_combo(note, required_tags):
        return False
    return True


def _write_notes_csv(notes: list[dict], mode: str, profile_id: str, output_csv: str = "") -> str:
    """将抓取结果写入 CSV，返回最终路径。"""
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    if output_csv:
        path = Path(output_csv).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = TABLE_DIR / f"xhs_pull_{mode}_{_safe_profile_id(profile_id)}_{ts}.csv"

    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for note in notes:
            writer.writerow(
                [
                    note.get("title", ""),
                    note.get("author", ""),
                    note.get("content", ""),
                    _format_tags_for_csv(note.get("tags", [])),
                    int(note.get("likes", 0)),
                    int(note.get("collect_count", 0)),
                    int(note.get("comment_count", 0)),
                    _format_images_for_csv(note.get("images", [])),
                    note.get("link", ""),
                    note.get("publish_time", ""),
                    note.get("collect_time", ""),
                ]
            )

    return str(path)


def _normalize_scrape_result_metrics(scrape_result: dict) -> dict:
    """将抓取结果中的统计字段统一转为稳定类型，减少主流程样板代码。"""
    return {
        "scanned_count": int(scrape_result.get("scanned_count", 0) or 0),
        "clicked_count": int(scrape_result.get("clicked_count", 0) or 0),
        "filtered_out_count": int(scrape_result.get("filtered_out_count", 0) or 0),
        "dedup_skip_count": int(scrape_result.get("dedup_skip_count", 0) or 0),
        "prefilter_out_count": int(scrape_result.get("prefilter_out_count", 0) or 0),
        "prefilter_mode": str(scrape_result.get("prefilter_mode") or ""),
        "completion_reason": str(scrape_result.get("completion_reason") or ""),
        "exhausted_all_notes": bool(scrape_result.get("exhausted_all_notes")),
    }


def run_scrape_framework(
    page,
    context,
    profile_id: str,
    mode: str,
    note_count: int,
    profile_url: str = "",
    keyword: str = "",
    min_likes: int = 0,
    min_comments: int = 0,
    min_collects: int = 0,
    required_tags_text: str = "",
    output_csv: str = "",
    history_titles: Optional[set[str]] = None,
) -> dict:
    """抓取执行框架：构建入口页、检测登录、列表页点卡片抓详情、导出 CSV。"""
    mode_clean = (mode or "").strip().lower()
    if mode_clean not in {"profile", "keyword"}:
        raise ValueError("mode must be profile or keyword")
    if int(note_count) <= 0:
        raise ValueError("note_count must be > 0")
    if mode_clean == "profile" and not profile_url.strip():
        raise ValueError("profile mode requires profile_url")
    if mode_clean == "keyword" and not keyword.strip():
        raise ValueError("keyword mode requires keyword")

    required_tags = _parse_required_tags(required_tags_text)

    list_url = profile_url.strip() if mode_clean == "profile" else _build_keyword_search_url(keyword.strip())

    page.goto(list_url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(random.randint(2200, 3400))

    login_state = _evaluate_login_state(page, context)
    if login_state.get("login_required"):
        return {
            "ok": False,
            "login_required": True,
            "message": "login required before scraping",
            "login_state": login_state,
        }

    scrape_result = _scrape_cards_by_click(
        page=page,
        context=context,
        list_url=list_url,
        note_count=note_count,
        min_likes=min_likes,
        min_comments=min_comments,
        min_collects=min_collects,
        required_tags=required_tags,
        history_titles=history_titles,
    )

    if not scrape_result.get("ok"):
        return scrape_result

    rows = scrape_result.get("rows", [])
    metrics = _normalize_scrape_result_metrics(scrape_result)

    csv_path = _write_notes_csv(rows, mode=mode_clean, profile_id=profile_id, output_csv=output_csv)
    
    # 追加到去重记录中
    _append_scraped_history(rows)
    if history_titles is not None:
        for r in rows:
            t = str(r.get("title") or "").strip()
            if t:
                history_titles.add(t)
    
    logger.info(
        "任务完成: 模式=%s, 抓取=%d 条, "
        "扫描=%d 条, 点击=%d 条, "
        "命中=%d 条, 去重=%d 条, CSV=%s",
        mode_clean, len(rows),
        metrics['scanned_count'], metrics['clicked_count'],
        len(rows), metrics['dedup_skip_count'], csv_path,
    )

    return {
        "ok": True,
        "mode": mode_clean,
        "input_url": list_url,
        "requested_count": note_count,
        "collected_count": len(rows),
        "scanned_count": metrics["scanned_count"],
        "clicked_count": metrics["clicked_count"],
        "filtered_out_count": metrics["filtered_out_count"],
        "prefilter_out_count": metrics["prefilter_out_count"],
        "dedup_skip_count": metrics["dedup_skip_count"],
        **metrics,
        "results": rows,
        "table_file_path": csv_path,
    }


def ensure_login(
    profile_id: str = "",
    profile_index: int = 1,
    target_url: str = DEFAULT_XHS_URL,
    bitbrowser_base_url: str = BITBROWSER_BASE_URL,
    poll_interval_sec: float = 2.0,
    wait_timeout_sec: int = LOGIN_RETRY_TIMEOUT_SEC,
    browser_mode: str = DEFAULT_BROWSER_MODE,
    chrome_user_data_dir: str = "",
    chrome_debug_port: int = CHROME_DEBUG_PORT,
    chrome_binary: str = "",
    keep_browser_open: bool = False,
    keep_profile_open: bool = False,
    after_login: Optional[Callable] = None,
) -> dict:
    """统一登录入口：按浏览器模式接管 BitBrowser 或本地 Chrome。"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        return {
            "ok": False,
            "error": "playwright not installed",
            "hint": "python -m pip install playwright && python -m playwright install chromium",
            "detail": str(exc),
        }

    mode = str(browser_mode or DEFAULT_BROWSER_MODE).strip().lower() or DEFAULT_BROWSER_MODE
    if mode not in {"bitbrowser", "chrome"}:
        return {
            "ok": False,
            "error": f"unsupported browser_mode: {browser_mode}",
            "browser_mode": mode,
        }

    selected_profile_id = ""
    browser = None
    chrome_process = None
    chrome_managed_pids: list[int] = []
    chrome_profile_dir = str(Path(chrome_user_data_dir or DEFAULT_CHROME_USER_DATA_DIR).expanduser().resolve())
    browser_target = ""
    keep_open = bool(keep_browser_open or keep_profile_open)

    def _browser_meta() -> dict:
        payload = {
            "browser_mode": mode,
            "browser_target": browser_target or (selected_profile_id if mode == "bitbrowser" else f"chrome_port_{int(chrome_debug_port or CHROME_DEBUG_PORT)}"),
        }
        if selected_profile_id:
            payload["profile_id"] = selected_profile_id
        if mode == "chrome":
            payload["chrome_user_data_dir"] = chrome_profile_dir
            payload["chrome_debug_port"] = int(chrome_debug_port or CHROME_DEBUG_PORT)
        return payload

    def _result(payload: dict) -> dict:
        return {**payload, **_browser_meta()}

    try:
        with sync_playwright() as playwright:
            if mode == "bitbrowser":
                selected_profile_id = _bb_resolve_profile_id(bitbrowser_base_url, profile_id, profile_index)
                browser_target = selected_profile_id
                ws_url = _bb_open_profile(bitbrowser_base_url, selected_profile_id)
                browser = playwright.chromium.connect_over_cdp(ws_url)
            else:
                chrome_runtime = _launch_or_connect_chrome(
                    chrome_user_data_dir=chrome_profile_dir,
                    chrome_debug_port=int(chrome_debug_port or CHROME_DEBUG_PORT),
                    chrome_binary=chrome_binary,
                    start_url=target_url,
                )
                browser_target = str(chrome_runtime.get("browser_target") or f"chrome_port_{int(chrome_debug_port or CHROME_DEBUG_PORT)}")
                chrome_process = chrome_runtime.get("process")
                chrome_managed_pids = [int(pid) for pid in (chrome_runtime.get("managed_pids") or []) if int(pid) > 0]
                browser = playwright.chromium.connect_over_cdp(str(chrome_runtime.get("ws_url") or ""))

            page = _pick_context_and_page(browser)
            context = page.context
            page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)

            if mode == "bitbrowser":
                persist_login_state = lambda: _persist_login_state(context, selected_profile_id, bitbrowser_base_url)
            else:
                persist_login_state = lambda: _persist_chrome_login_state(context, chrome_profile_dir)

            initial_login_state = _evaluate_login_state(page, context)
            login_required = bool(initial_login_state.get("login_required"))
            if login_required:
                logger.info("登录态检测: 失效，进入重新登录流程，请扫码完成登录。")
                qr_path = _capture_login_qr_with_fallback(page)
                if not qr_path:
                    return _result({
                        "ok": False,
                        "login_required": True,
                        "error": "qr_not_found",
                        "message": "login required but QR area was not detected",
                    })
                logger.info("二维码已生成: %s", qr_path)
                logger.info("QR_IMAGE_PATH: %s", qr_path)
                logger.info("请扫描上方二维码完成登录...")
                try:
                    args_obj = _parse_args()
                    _notify_qr(args_obj, qr_path)
                except Exception:
                    pass

                timeout = int(wait_timeout_sec)
                wait_result = _wait_for_login_and_refresh_cookie(
                    page=page,
                    poll_interval_sec=poll_interval_sec,
                    wait_timeout_sec=timeout if timeout > 0 else LOGIN_RETRY_TIMEOUT_SEC,
                    persist_login_state=persist_login_state,
                )
                if not wait_result.get("ok"):
                    return _result({
                        "ok": False,
                        "login_required": True,
                        "message": wait_result.get("message", "login not finished"),
                        "qr_image_path": qr_path,
                    })
                cookie_sync = wait_result
            else:
                logger.info("登录态检测: 正常，继续执行抓取任务。")
                cookie_sync = persist_login_state()

            final_login_state = _evaluate_login_state(page, context)
            after_login_result = None
            if callable(after_login):
                try:
                    after_login_result = after_login(page, context, browser_target)
                except TypeError:
                    after_login_result = after_login(page, context)

            try:
                current_url = page.url or ""
            except Exception:
                current_url = ""

            result = _result({
                "ok": True,
                "login_required": False,
                "message": (
                    "login state recovered, continue scraping"
                    if login_required
                    else "login state valid, continue scraping"
                ),
                "current_url": current_url,
                "initial_login_state": initial_login_state,
                "login_state": final_login_state,
                **cookie_sync,
            })
            if after_login_result is not None:
                result["after_login_result"] = after_login_result
            return result

    except Exception as exc:
        error_text = str(exc)
        error_type = _classify_immediate_abort_error(error_text)
        if error_type:
            logger.critical("FATAL_ABORT: %s: %s", error_type, error_text)
        return _result({
            "ok": False,
            "error": error_text,
        })
    finally:
        should_close = not keep_open
        if should_close and browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        if should_close and mode == "bitbrowser" and selected_profile_id:
            try:
                _bb_close_profile(bitbrowser_base_url, selected_profile_id)
            except Exception:
                pass
        if should_close and mode == "chrome":
            _terminate_subprocess(chrome_process, force=False)
            # attach 到已有调试端点时没有 subprocess 句柄，这里按端口和 profile 定位并回收 Chrome 进程。
            if chrome_managed_pids:
                _terminate_pid_list(chrome_managed_pids, force=False)
                time.sleep(0.3)
                _terminate_pid_list(chrome_managed_pids, force=True)


def _parse_args() -> argparse.Namespace:
    """定义命令行参数。"""
    parser = argparse.ArgumentParser(description="XHS semi-auto login via BitBrowser/Chrome + Playwright")
    parser.add_argument("--browser-mode", choices=["bitbrowser", "chrome"], default=DEFAULT_BROWSER_MODE, help="Browser backend")
    parser.add_argument("--profile-id", default="", help="BitBrowser profile id (default: first available)")
    parser.add_argument(
        "--profile-index",
        type=int,
        default=1,
        help="BitBrowser profile sequence index (1-based, default 1). Ignored when --profile-id is set",
    )
    parser.add_argument("--target-url", default=DEFAULT_XHS_URL, help="Login bootstrap URL")
    parser.add_argument("--bitbrowser-url", default=BITBROWSER_BASE_URL, help="BitBrowser API base URL")
    parser.add_argument("--chrome-binary", default="", help="Local Chrome binary path for chrome mode")
    parser.add_argument(
        "--chrome-user-data-dir",
        default=str(DEFAULT_CHROME_USER_DATA_DIR),
        help="Chrome user data dir for chrome mode (default: skills/xhs-scraper/chrome-profile)",
    )
    parser.add_argument("--chrome-debug-port", type=int, default=CHROME_DEBUG_PORT, help="Chrome remote debugging port for chrome mode")
    parser.add_argument("--poll-interval", type=float, default=2.0, help="Polling interval seconds")
    parser.add_argument(
        "--wait-timeout",
        type=int,
        default=LOGIN_RETRY_TIMEOUT_SEC,
        help="Login wait timeout seconds, <=0 will fallback to 300 seconds (5 minutes)",
    )
    parser.add_argument(
        "--keep-profile-open",
        action="store_true",
        help="Backward-compatible alias: do not close BitBrowser profile after script exits",
    )
    parser.add_argument(
        "--keep-browser-open",
        action="store_true",
        help="Compatibility flag: do not close a browser launched by this script after exit",
    )
    parser.add_argument("--mode", choices=["profile", "keyword", "note"], default="profile", help="Scrape mode")
    parser.add_argument("--profile-url", default="", help="Blogger profile URL for profile mode")
    parser.add_argument("--note-url", default="", help="Note URL(s) for note mode, comma-separated. Supports xhslink.com short links.")
    parser.add_argument("--keyword", default="", help="Keyword for keyword mode")
    parser.add_argument("--note-count", type=int, default=1, help="Required: number of notes to scrape")
    parser.add_argument("--min-likes", type=int, default=0, help="Optional: min likes filter")
    parser.add_argument("--min-comments", type=int, default=0, help="Optional: min comments filter")
    parser.add_argument("--min-collects", type=int, default=0, help="Optional: min collects filter")
    parser.add_argument(
        "--required-tags",
        default="",
        help="Optional: tag combo filter, split by comma/space, e.g. '#养生,#睡眠'",
    )
    parser.add_argument("--output-csv", default="", help="Optional: explicit csv output path")
    parser.add_argument("--notify-receive-id", default="", help="Feishu chat_id or open_id")
    parser.add_argument("--notify-id-type", choices=["chat_id", "open_id"], default="chat_id", help="Feishu id type")
    parser.add_argument("--feishu-app-id", default="", help="Feishu App ID")
    parser.add_argument("--feishu-app-secret", default="", help="Feishu App Secret")
    return parser.parse_args()


def _run_note_mode(page, context, selected_profile_id: str, args, targets: list[str], history_titles) -> dict:
    """note 模式：逐个打开笔记链接，提取详情，导出 CSV。"""
    _notify_user(args, f"🚀 笔记直抓模式，共识别到 {len(targets)} 条笔记链接，将依次抓取。")

    rows: list[dict] = []
    results: list[dict] = []
    consecutive_failures = 0
    all_csv_paths: list[str] = []

    for i, note_url in enumerate(targets, 1):
        _notify_user(args, f"▶️ 正在抓取 [{i}/{len(targets)}]: {note_url}")
        try:
            page.goto(note_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(random.randint(2200, 3800))

            # 检测登录态
            if _is_login_required(page):
                _notify_user(args, f"❌ [{i}/{len(targets)}] 需要登录，终止抓取。")
                return {
                    "ok": False,
                    "login_required": True,
                    "message": "login required during note scraping",
                    "collected_count": len(rows),
                }

            detail = _extract_note_detail_from_current_page(page, note_url)

            if detail.get("login_required"):
                _notify_user(args, f"❌ [{i}/{len(targets)}] 页面检测需要登录，终止抓取。")
                return {
                    "ok": False,
                    "login_required": True,
                    "message": "login required during note detail extraction",
                    "collected_count": len(rows),
                }

            title = str(detail.get("title") or "").strip()
            if not title:
                consecutive_failures += 1
                _notify_user(args, f"⚠️ [{i}/{len(targets)}] 未能提取到标题，可能页面加载异常。")
                results.append({"ok": False, "url": note_url, "error": "empty title"})
                if consecutive_failures >= 5:
                    _notify_user(args, "🚨 连续 5 个笔记抓取失败，触发熔断机制！")
                    break
                continue

            # 去重检查
            if history_titles is not None and title in history_titles:
                _notify_user(args, f"⏭️ [{i}/{len(targets)}] 标题重复，跳过: {title[:30]}...")
                continue

            consecutive_failures = 0
            rows.append(detail)
            results.append({"ok": True, "url": note_url, "title": title})

            if history_titles is not None:
                history_titles.add(title)

            likes = detail.get("likes", 0)
            collects = detail.get("collect_count", 0)
            comments = detail.get("comment_count", 0)
            _notify_user(
                args,
                f"✅ [{i}/{len(targets)}] 抓取成功: {title[:30]}... "
                f"(❤️{likes} ⭐{collects} 💬{comments})",
            )

        except Exception as e:
            consecutive_failures += 1
            _notify_user(args, f"❌ [{i}/{len(targets)}] 发生异常：{str(e)}")
            results.append({"ok": False, "url": note_url, "error": str(e)})
            if consecutive_failures >= 5:
                _notify_user(args, "🚨 连续 5 个笔记抓取失败，触发熔断机制！")
                break

        # 拟人化：笔记间随机停顿
        if i < len(targets):
            pause = random.uniform(2.0, 5.0)
            logger.debug("笔记间停顿 %.1fs", pause)
            time.sleep(pause)

    # 写入 CSV
    csv_path = ""
    if rows:
        csv_path = _write_notes_csv(rows, mode="note", profile_id=selected_profile_id, output_csv=args.output_csv)
        _append_scraped_history(rows)
        all_csv_paths.append(csv_path)

    success_count = sum(1 for r in results if r.get("ok"))
    fail_count = len(targets) - success_count
    summary = (
        f"📊 小红书笔记直抓任务完成\n\n"
        f"总笔记数：{len(targets)}\n"
        f"成功：{success_count} | 失败：{fail_count}\n"
        f"抓取笔记：{len(rows)} 条\n"
    )
    if csv_path:
        summary += f"CSV 文件：{csv_path}\n"
    logger.info(summary)
    _notify_user(args, summary)

    return {
        "ok": success_count > 0,
        "mode": "note",
        "results": results,
        "rows": rows,
        "table_file_paths": all_csv_paths,
        "table_file_path": csv_path,
        "total_targets": len(targets),
        "success_count": success_count,
        "fail_count": fail_count,
        "collected_count": len(rows),
        "total_collected": len(rows),
        "total_scanned": len(targets),
        "total_clicked": len(targets),
        "total_dedup": 0,
    }


def main() -> None:
    """CLI 主入口：参数校验、登录检测、抓取执行与结果输出。"""
    args = _parse_args()

    # ---- 兜底：自动清除 Agent 可能传入的 chat:/open: 前缀 ----
    if args.notify_receive_id:
        for prefix in ("chat:", "open:"):
            if args.notify_receive_id.startswith(prefix):
                args.notify_receive_id = args.notify_receive_id[len(prefix):]
                break

    # 先根据模式推导第一个目标的登录入口，保证登录检测与实际抓取页面一致。
    login_target_url = args.target_url
    if args.mode == "profile" and args.profile_url.strip():
        # 获取第一个有效 URL 作为检测页（含短链解析）
        urls = re.findall(r"https?://[^\s,]+", args.profile_url)
        if urls:
            login_target_url = _resolve_xhs_short_link(urls[0].strip())
    elif args.mode == "note" and args.note_url.strip():
        urls = re.findall(r"https?://[^\s,]+", args.note_url)
        if urls:
            login_target_url = _resolve_xhs_short_link(urls[0].strip())
    elif args.mode == "keyword" and args.keyword.strip():
        kws = [k.strip() for k in args.keyword.replace("，", ",").split(",") if k.strip()]
        if kws:
            login_target_url = _build_keyword_search_url(kws[0])

    if args.mode in ("profile", "keyword") and args.note_count <= 0:
        logger.error(json.dumps({"ok": False, "error": "note_count must be > 0"}, ensure_ascii=False, indent=2))
        return
    if args.mode == "profile" and not args.profile_url.strip():
        logger.error(json.dumps({"ok": False, "error": "profile mode requires --profile-url"}, ensure_ascii=False, indent=2))
        return
    if args.mode == "keyword" and not args.keyword.strip():
        logger.error(json.dumps({"ok": False, "error": "keyword mode requires --keyword"}, ensure_ascii=False, indent=2))
        return
    if args.mode == "note" and not args.note_url.strip():
        logger.error(json.dumps({"ok": False, "error": "note mode requires --note-url"}, ensure_ascii=False, indent=2))
        return

    cleanup = cleanup_before_run()
    logger.info(
        "抓取前清理完成: 删除历史表格 %d 个, 二维码截图 %d 个, 附件图片 %d 个。",
        cleanup.get('removed_table_files', 0),
        cleanup.get('removed_qr_files', 0),
        cleanup.get('removed_attachment_files', 0),
    )

    # 将抓取框架作为登录成功后的回调执行，复用同一浏览器上下文。
    def _after_login(page, context, selected_profile_id: str):
        # 每次任务执行前清空本地历史去重文件，使得去重仅在单次执行（单/多目标间）有效
        if HISTORY_FILE.exists():
            try:
                HISTORY_FILE.unlink()
            except Exception:
                pass
        
        history_titles = _load_scraped_titles()
        
        # 提取目标队列
        if args.mode == "note":
            targets = re.findall(r"https?://[^\s,]+", args.note_url)
            targets = [t.strip().rstrip("',\"") for t in targets]
            targets = [t for t in targets if t]
            targets = _resolve_target_urls(targets)
        elif args.mode == "profile":
            targets = re.findall(r"https?://[^\s,]+", args.profile_url)
            targets = [t.strip().rstrip("',\"") for t in targets]
            targets = [t for t in targets if t]
            # 解析短链接（xhslink.com -> xiaohongshu.com）
            targets = _resolve_target_urls(targets)
        else:
            targets = [k.strip() for k in args.keyword.replace("，", ",").split(",") if k.strip()]
            
        if not targets:
            return {"ok": False, "error": "No valid targets found"}
            
        # 边界条件处理
        if len(targets) > 10:
            _notify_user(args, f"⚠️ 检测到 {len(targets)} 个目标，超出上限 10 个，将只处理前 10 个。")
            targets = targets[:10]

        # ---- note 模式：直接抓取单篇笔记详情 ----
        if args.mode == "note":
            return _run_note_mode(page, context, selected_profile_id, args, targets, history_titles)

        # ---- profile / keyword 模式 ----
        note_count = args.note_count
        if note_count > 200:
            note_count = 200
            
        _notify_user(args, f"🚀 共识别到 {len(targets)} 个目标，将依次抓取（单次最多 {note_count} 条）。")

        results = []
        consecutive_failures = 0
        total_scanned = 0
        total_clicked = 0
        total_collected = 0
        total_dedup = 0
        all_csv_paths = []
        
        for i, target in enumerate(targets, 1):
            _notify_user(args, f"▶️ 正在抓取 [{i}/{len(targets)}]: {target}")
            try:
                res = run_scrape_framework(
                    page=page,
                    context=context,
                    profile_id=selected_profile_id,
                    mode=args.mode,
                    note_count=note_count,
                    profile_url=target if args.mode == "profile" else "",
                    keyword=target if args.mode == "keyword" else "",
                    min_likes=args.min_likes,
                    min_comments=args.min_comments,
                    min_collects=args.min_collects,
                    required_tags_text=args.required_tags,
                    output_csv=args.output_csv,
                    history_titles=history_titles,
                )
                
                if res.get("ok"):
                    consecutive_failures = 0
                    sc = res.get('scanned_count', 0)
                    cl = res.get('clicked_count', 0)
                    co = res.get('collected_count', 0)
                    d = res.get('dedup_skip_count', 0)
                    total_scanned += sc
                    total_clicked += cl
                    total_collected += co
                    total_dedup += d
                    all_csv_paths.extend([res.get("table_file_path")] if res.get("table_file_path") else [])
                    results.append(res)
                    _notify_user(args, f"✅ [{i}/{len(targets)}] 抓取完成：扫描 {sc} 条，点击 {cl} 条，命中 {co} 条，去重跳过 {d} 条。")
                else:
                    consecutive_failures += 1
                    err = res.get("error", res.get("message", "unknown"))
                    _notify_user(args, f"❌ [{i}/{len(targets)}] 抓取失败：{err}")
                    
            except Exception as e:
                consecutive_failures += 1
                _notify_user(args, f"❌ [{i}/{len(targets)}] 发生异常：{str(e)}")
                
            if consecutive_failures >= 5:
                _notify_user(args, "🚨 连续 5 个任务失败，触发熔断机制，终止后续队列！")
                break

            # ---- 拟人化：任务间随机停顿，防止风控 ----
            if i < len(targets):
                pause = random.uniform(3.0, 8.0)
                logger.debug("任务间停顿 %.1fs", pause)
                time.sleep(pause)
                
        success_count = sum(1 for r in results if r.get("ok"))
        fail_count = len(targets) - success_count
        summary = (
            f"📊 小红书抓取任务完成\n\n"
            f"总目标数：{len(targets)}\n"
            f"成功：{success_count} | 失败：{fail_count}\n"
            f"累积扫描笔记：{total_scanned} 条\n"
            f"累积点击笔记：{total_clicked} 条\n"
            f"累积命中笔记：{total_collected} 条\n"
            f"累积去重跳过：{total_dedup} 条\n"
        )
        logger.info(summary)

        return {
            "ok": success_count > 0,
            "results": results,
            "table_file_paths": all_csv_paths,
            "table_file_path": all_csv_paths[-1] if all_csv_paths else "",
            "total_targets": len(targets),
            "success_count": success_count,
            "fail_count": fail_count,
            "total_scanned": total_scanned,
            "total_clicked": total_clicked,
            "total_collected": total_collected,
            "total_dedup": total_dedup,
        }

    _notify_user(args, f"🚀 开始抓取任务（模式: {args.mode}）")

    result = ensure_login(
        profile_id=args.profile_id,
        profile_index=args.profile_index,
        target_url=login_target_url,
        bitbrowser_base_url=args.bitbrowser_url,
        poll_interval_sec=args.poll_interval,
        wait_timeout_sec=args.wait_timeout,
        browser_mode=args.browser_mode,
        chrome_user_data_dir=args.chrome_user_data_dir,
        chrome_debug_port=args.chrome_debug_port,
        chrome_binary=args.chrome_binary,
        keep_browser_open=args.keep_browser_open,
        keep_profile_open=args.keep_profile_open,
        after_login=_after_login,
    )

    scrape_result = result.get("after_login_result")
    if isinstance(scrape_result, dict):
        result["scrape"] = scrape_result
        if not scrape_result.get("ok"):
            # 抓取失败，但需要区分是登录问题还是其他问题
            scrape_login_required = scrape_result.get("login_required", False)
            scrape_has_output = bool(scrape_result.get("table_file_path"))
            
            # 如果有 CSV 输出，说明抓取实际上成功了，忽略登录标记
            if scrape_has_output:
                # 抓取成功，覆盖登录状态
                result["login_required"] = False
                result["ok"] = True
            else:
                result["ok"] = False
                result["error"] = scrape_result.get("message", "scrape failed")
                # 保留 login_required 状态用于错误报告

    logger.info(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
