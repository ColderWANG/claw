#!/usr/bin/env python3
"""
比特浏览器 API 控制工具
BitBrowser HTTP API Client
"""

import requests
import json
from typing import Optional, Dict, Any

class BitBrowserClient:
    """比特浏览器 API 客户端"""
    
    def __init__(self, host: str = "127.0.0.1", port: int = 52008):
        self.base_url = f"http://{host}:{port}"
        self.session = requests.Session()
    
    def get_browser_list(self) -> Dict[str, Any]:
        """获取浏览器窗口列表"""
        try:
            resp = self.session.get(f"{self.base_url}/browser/list")
            return resp.json()
        except Exception as e:
            return {"error": str(e)}
    
    def open_browser(self, browser_id: str) -> Dict[str, Any]:
        """打开指定浏览器窗口，返回调试端口"""
        try:
            resp = self.session.post(
                f"{self.base_url}/browser/open",
                json={"browserId": browser_id}
            )
            return resp.json()
        except Exception as e:
            return {"error": str(e)}
    
    def close_browser(self, browser_id: str) -> Dict[str, Any]:
        """关闭浏览器窗口"""
        try:
            resp = self.session.post(
                f"{self.base_url}/browser/close",
                json={"browserId": browser_id}
            )
            return resp.json()
        except Exception as e:
            return {"error": str(e)}
    
    def create_browser(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """创建新的浏览器配置"""
        try:
            resp = self.session.post(
                f"{self.base_url}/browser/create",
                json=config
            )
            return resp.json()
        except Exception as e:
            return {"error": str(e)}

# CLI 入口
if __name__ == "__main__":
    import sys
    
    client = BitBrowserClient()
    
    if len(sys.argv) < 2:
        print("Usage: python bitbrowser_api.py <command> [args]")
        print("Commands: list, open <id>, close <id>")
        sys.exit(1)
    
    cmd = sys.argv[1]
    
    if cmd == "list":
        result = client.get_browser_list()
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif cmd == "open" and len(sys.argv) > 2:
        result = client.open_browser(sys.argv[2])
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif cmd == "close" and len(sys.argv) > 2:
        result = client.close_browser(sys.argv[2])
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"Unknown command: {cmd}")
