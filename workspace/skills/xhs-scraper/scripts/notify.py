#!/usr/bin/env python3
"""飞书通知工具 — 通过飞书 API 发送文本/图片/二维码消息。"""

import argparse
import json
import os
import sys

import requests

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)

# ── 清除代理（确保直连飞书 API） ──
for _k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
    os.environ.pop(_k, None)

# ── 凭证 ──

def _load_env():
    """从 skill .env 加载环境变量。"""
    env_path = os.path.join(SKILL_DIR, ".env")
    if os.path.isfile(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())


def _get_tenant_token() -> str:
    app_id = os.environ.get("FEISHU_APP_ID", "")
    app_secret = os.environ.get("FEISHU_APP_SECRET", "")
    if not app_id or not app_secret:
        sys.exit("❌ 缺少 FEISHU_APP_ID 或 FEISHU_APP_SECRET")
    r = requests.post(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        json={"app_id": app_id, "app_secret": app_secret},
        timeout=10,
    )
    token = r.json().get("tenant_access_token", "")
    if not token:
        sys.exit(f"❌ 获取 token 失败: {r.text}")
    return token


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

# ── 发送 ──

def _send_text(token: str, receive_id: str, id_type: str, text: str):
    r = requests.post(
        f"https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type={id_type}",
        headers=_headers(token),
        json={"receive_id": receive_id, "msg_type": "text",
              "content": json.dumps({"text": text})},
        timeout=10,
    )
    data = r.json()
    if data.get("code", -1) != 0:
        print(f"⚠️ 文本发送失败: {data.get('msg', data)}", file=sys.stderr)
    return data


def _upload_image(token: str, path: str) -> str:
    with open(path, "rb") as f:
        r = requests.post(
            "https://open.feishu.cn/open-apis/im/v1/images",
            headers={"Authorization": f"Bearer {token}"},
            data={"image_type": "message"},
            files={"image": (os.path.basename(path), f, "image/png")},
            timeout=30,
        )
    key = r.json().get("data", {}).get("image_key", "")
    if not key:
        print(f"⚠️ 图片上传失败: {r.text}", file=sys.stderr)
    return key


def _send_image(token: str, receive_id: str, id_type: str, image_key: str):
    r = requests.post(
        f"https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type={id_type}",
        headers=_headers(token),
        json={"receive_id": receive_id, "msg_type": "image",
              "content": json.dumps({"image_key": image_key})},
        timeout=10,
    )
    data = r.json()
    if data.get("code", -1) != 0:
        print(f"⚠️ 图片发送失败: {data.get('msg', data)}", file=sys.stderr)
    return data

# ── CLI ──

def main():
    _load_env()

    parser = argparse.ArgumentParser(description="飞书通知工具")
    sub = parser.add_subparsers(dest="cmd")

    # text
    p_text = sub.add_parser("text", help="发送文本消息")
    p_text.add_argument("--receive-id", required=True, help="chat_id 或 open_id")
    p_text.add_argument("--id-type", default="chat_id", choices=["chat_id", "open_id"], help="ID 类型")
    p_text.add_argument("-m", "--message", required=True, help="消息内容")

    # image
    p_img = sub.add_parser("image", help="发送图片消息")
    p_img.add_argument("--receive-id", required=True, help="chat_id 或 open_id")
    p_img.add_argument("--id-type", default="chat_id", choices=["chat_id", "open_id"], help="ID 类型")
    p_img.add_argument("--image-path", required=True, help="图片文件路径")

    # qr (text + image combo)
    p_qr = sub.add_parser("qr", help="发送二维码登录提醒")
    p_qr.add_argument("--receive-id", required=True, help="chat_id 或 open_id")
    p_qr.add_argument("--id-type", default="chat_id", choices=["chat_id", "open_id"], help="ID 类型")
    p_qr.add_argument("--image-path", required=True, help="二维码图片路径")

    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        sys.exit(1)

    token = _get_tenant_token()

    if args.cmd == "text":
        _send_text(token, args.receive_id, args.id_type, args.message)
        print("✅ 发送成功")

    elif args.cmd == "image":
        key = _upload_image(token, args.image_path)
        if key:
            _send_image(token, args.receive_id, args.id_type, key)
            print("✅ 发送成功")

    elif args.cmd == "qr":
        _send_text(token, args.receive_id, args.id_type,
                   "🔐 检测到小红书登录失效，请扫码完成登录，抓取任务会在登录恢复后继续执行。")
        key = _upload_image(token, args.image_path)
        if key:
            _send_image(token, args.receive_id, args.id_type, key)
            print("✅ 发送成功")


if __name__ == "__main__":
    main()
