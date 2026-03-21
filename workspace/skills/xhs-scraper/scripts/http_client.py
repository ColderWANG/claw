#!/usr/bin/env python3
"""统一 HTTP 客户端模块。

基于 ``urllib`` 实现，不引入额外第三方依赖。提供：
- 通用 ``http_request`` —— 支持 GET/POST、JSON 编解码、可配置重试与指数退避
- 简化封装 ``http_post_json`` / ``http_get_json``
"""

from __future__ import annotations

import json
import time
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from log_config import setup_logger

logger = setup_logger("http")


class HttpRequestError(RuntimeError):
    """HTTP 请求失败时抛出的异常，携带结构化错误信息。"""

    def __init__(self, message: str, *, status_code: int = 0, response_body: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


def http_request(
    url: str,
    *,
    method: str = "GET",
    data: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    timeout: int = 30,
    max_retries: int = 3,
    retry_on: tuple[int, ...] = (500, 502, 503, 504),
) -> dict[str, Any]:
    """发送 HTTP 请求并返回 JSON 响应。

    Args:
        url: 请求地址。
        method: HTTP 方法。
        data: POST/PUT 请求体（自动序列化为 JSON）。
        headers: 额外请求头。
        timeout: 超时秒数。
        max_retries: 最大尝试次数（含首次）。
        retry_on: 需要重试的 HTTP 状态码集合。

    Returns:
        解析后的 JSON 字典。

    Raises:
        HttpRequestError: 请求失败或响应非 JSON。
    """
    req_headers = dict(headers or {})

    if data is not None:
        req_data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    else:
        req_data = None

    req_headers.setdefault("Accept", "application/json")

    last_error: Optional[Exception] = None
    retry_delay = 1.0

    for attempt in range(max(1, max_retries)):
        req = Request(url, data=req_data, headers=req_headers, method=method)
        try:
            with urlopen(req, timeout=timeout) as resp:
                text = resp.read().decode("utf-8", errors="ignore")
            try:
                return json.loads(text)
            except json.JSONDecodeError as exc:
                raise HttpRequestError(
                    f"{url} returned non-JSON: {text[:200]}",
                    response_body=text[:500],
                ) from exc

        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")
            last_error = HttpRequestError(
                f"HTTP {exc.code}: {body[:200]}",
                status_code=exc.code,
                response_body=body[:500],
            )
            if exc.code not in retry_on:
                break  # 不可重试的状态码，立即停止

        except URLError as exc:
            last_error = HttpRequestError(f"request failed for {url}: {exc}")

        except Exception as exc:
            last_error = HttpRequestError(f"unexpected error for {url}: {exc}")

        if attempt + 1 < max(1, max_retries):
            logger.warning(
                "请求失败 (attempt %d/%d): %s — %.1fs 后重试",
                attempt + 1,
                max_retries,
                last_error,
                retry_delay,
            )
            time.sleep(retry_delay)
            retry_delay *= 2  # 指数退避

    raise last_error or HttpRequestError(f"request failed for {url}: unknown error")


def http_post_json(url: str, payload: dict[str, Any], *, timeout: int = 20, max_retries: int = 1) -> dict[str, Any]:
    """简化的 POST JSON 请求，默认不重试。"""
    return http_request(url, method="POST", data=payload, timeout=timeout, max_retries=max_retries)


def http_get_json(url: str, *, timeout: int = 10, max_retries: int = 1) -> dict[str, Any]:
    """简化的 GET JSON 请求，默认不重试。"""
    return http_request(url, method="GET", timeout=timeout, max_retries=max_retries)
