#!/usr/bin/env python3
"""飞书通知工具 — 发送文本/图片/二维码消息。

可作为 CLI 调用，也可作为模块导入：
    from notify import send_text, send_image, send_qr
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
from pathlib import Path
from typing import Optional
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from log_config import setup_logger

logger = setup_logger("notify")

FEISHU_API_BASE = "https://open.feishu.cn/open-apis"

for _k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
    os.environ.pop(_k, None)


def _get_token(app_id: str, app_secret: str) -> str:
    """获取飞书 tenant_access_token。"""
    url = f"{FEISHU_API_BASE}/auth/v3/tenant_access_token/internal"
    req = Request(url, data=json.dumps({"app_id": app_id, "app_secret": app_secret}).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode())
    if data.get("code") != 0:
        raise RuntimeError(f"get token failed: {data.get('msg')}")
    return data["tenant_access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def send_text(receive_id: str, text: str, *, id_type: str = "chat_id", token: Optional[str] = None, app_id: str = "", app_secret: str = "") -> dict:
    """发送文本消息。token 或 app_id+app_secret 二选一。"""
    if not token:
        token = _get_token(app_id, app_secret)
    url = f"{FEISHU_API_BASE}/im/v1/messages?receive_id_type={id_type}"
    payload = {"receive_id": receive_id, "msg_type": "text", "content": json.dumps({"text": text})}
    req = Request(url, data=json.dumps(payload).encode(), headers=_headers(token), method="POST")
    try:
        with urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except Exception as exc:
        logger.error("文本发送失败: %s", exc)
        return {"code": -1, "msg": str(exc)}


def upload_image(image_path: str, *, token: Optional[str] = None, app_id: str = "", app_secret: str = "") -> str:
    """上传图片到飞书，返回 image_key。"""
    if not token:
        token = _get_token(app_id, app_secret)
    path = Path(image_path)
    if not path.is_file():
        return ""
    content_type = mimetypes.guess_type(str(path))[0] or "image/png"
    boundary = "----FeishuFormBoundary" + os.urandom(8).hex()
    body = b"".join([
        f"--{boundary}\r\n".encode(), b'Content-Disposition: form-data; name="image_type"\r\n\r\nmessage\r\n',
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="image"; filename="{path.name}"\r\nContent-Type: {content_type}\r\n\r\n'.encode(),
        path.read_bytes(), b"\r\n", f"--{boundary}--\r\n".encode(),
    ])
    req = Request(f"{FEISHU_API_BASE}/im/v1/images", data=body, headers={"Authorization": f"Bearer {token}", "Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST")
    try:
        with urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
        return (data.get("data") or {}).get("image_key", "")
    except Exception as exc:
        logger.error("图片上传失败: %s", exc)
        return ""


def send_image(receive_id: str, image_key: str, *, id_type: str = "chat_id", token: Optional[str] = None, app_id: str = "", app_secret: str = "") -> dict:
    """发送图片消息。"""
    if not token:
        token = _get_token(app_id, app_secret)
    url = f"{FEISHU_API_BASE}/im/v1/messages?receive_id_type={id_type}"
    payload = {"receive_id": receive_id, "msg_type": "image", "content": json.dumps({"image_key": image_key})}
    req = Request(url, data=json.dumps(payload).encode(), headers=_headers(token), method="POST")
    try:
        with urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except Exception as exc:
        logger.error("图片发送失败: %s", exc)
        return {"code": -1, "msg": str(exc)}


def send_qr(receive_id: str, image_path: str, *, id_type: str = "chat_id", token: Optional[str] = None, app_id: str = "", app_secret: str = "") -> dict:
    """发送二维码登录提醒（文本+图片）。"""
    if not token:
        token = _get_token(app_id, app_secret)
    send_text(receive_id, "🔐 检测到小红书登录失效，请扫码完成登录。", id_type=id_type, token=token)
    key = upload_image(image_path, token=token)
    if key:
        return send_image(receive_id, key, id_type=id_type, token=token)
    return {"code": -1, "msg": "image upload failed"}


def main():
    parser = argparse.ArgumentParser(description="飞书通知工具")
    parser.add_argument("--feishu-app-id", default="", help="飞书 App ID")
    parser.add_argument("--feishu-app-secret", default="", help="飞书 App Secret")
    sub = parser.add_subparsers(dest="cmd")

    for name in ("text", "image", "qr"):
        p = sub.add_parser(name)
        p.add_argument("--receive-id", required=True)
        p.add_argument("--id-type", default="chat_id", choices=["chat_id", "open_id"])
    sub.choices["text"].add_argument("-m", "--message", required=True)
    sub.choices["image"].add_argument("--image-path", required=True)
    sub.choices["qr"].add_argument("--image-path", required=True)

    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        sys.exit(1)

    token = _get_token(args.feishu_app_id, args.feishu_app_secret)

    if args.cmd == "text":
        send_text(args.receive_id, args.message, id_type=args.id_type, token=token)
    elif args.cmd == "image":
        key = upload_image(args.image_path, token=token)
        if key:
            send_image(args.receive_id, key, id_type=args.id_type, token=token)
    elif args.cmd == "qr":
        send_qr(args.receive_id, args.image_path, id_type=args.id_type, token=token)


if __name__ == "__main__":
    main()
