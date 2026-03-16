# TOOLS.md - Local Notes

Skills define _how_ tools work. This file is for _your_ specifics — the stuff that's unique to your setup.

## What Goes Here

Things like:

- Camera names and locations
- SSH hosts and aliases
- Preferred voices for TTS
- Speaker/room names
- Device nicknames
- Anything environment-specific

## Examples

```markdown
### Cameras

- living-room → Main area, 180° wide angle
- front-door → Entrance, motion-triggered

### SSH

- home-server → 192.168.1.100, user: admin

### TTS

- Preferred voice: "Nova" (warm, slightly British)
- Default speaker: Kitchen HomePod
```

## Why Separate?

Skills are shared. Your setup is yours. Keeping them apart means you can update skills without losing your notes, and share skills without leaking your infrastructure.

---

## Python Environment

- **Default:** miniconda `claw` environment
- **Python:** `/opt/homebrew/Caskroom/miniconda/base/envs/claw/bin/python` (3.11.14)
- **Pip:** `/opt/homebrew/Caskroom/miniconda/base/envs/claw/bin/pip`
- **Conda base:** `/opt/homebrew/Caskroom/miniconda/base`

### Activate
```bash
source /opt/homebrew/Caskroom/miniconda/base/bin/activate claw
```

## Web Search

- **DrissionPage** v4.1.1.2 已安装
- 搜索引擎：DuckDuckGo（无需 API Key）
- Session 模式：快速，无需启动浏览器

### 示例
```python
from DrissionPage import SessionPage
page = SessionPage()
page.get('https://html.duckduckgo.com/html/', params={'q': '搜索内容'})
results = page.eles('css:.result__a')
```

## 小红书抓取配置

- **浏览器模式**: chrome (默认)
- **Chrome 调试端口**: 9222
- **启动参数**: `--browser-mode chrome`

## 飞书机器人配置清单

新飞书机器人配置步骤：

### 1. 更新凭证
编辑 `~/.openclaw/openclaw.json`：
```json
"channels": {
  "feishu": {
    "enabled": true,
    "dmPolicy": "pairing",  // 或 "open" 无需配对
    "accounts": {
      "main": {
        "appId": "cli_xxx",
        "appSecret": "xxx"
      }
    }
  }
}
```

### 2. 飞书开放平台配置
- **事件订阅方式**: 长连接 (WebSocket)
- **必须订阅的事件**:
  - `im.message.receive_v1` - 接收消息 ⚠️ 必需！
  - `im.chat.access_event.bot_p2p_chat_entered_v1` - 进入私聊（可选）
- **权限管理**: 确保消息相关权限已开启

### 3. 重启 Gateway
```bash
openclaw gateway restart
```

### 4. 验证
查看日志确认 WebSocket 连接和事件接收：
```bash
tail -f /tmp/openclaw/openclaw-$(date +%Y-%m-%d).log | grep -i "feishu\|event\|message"
```

### 常见问题
- WebSocket 连接成功但无消息 → 检查是否订阅了 `im.message.receive_v1`
- 配对模式无法对话 → 确认是否完成配对确认

---

Add whatever helps you do your job. This is your cheat sheet.
