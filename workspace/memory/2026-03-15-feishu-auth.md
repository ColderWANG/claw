# Session: 2026-03-15 13:40:17 UTC

- **Session Key**: agent:main:main
- **Session ID**: 58368427-0d1f-46d4-8385-fee7aebc34f5
- **Source**: gateway:sessions.reset

## Conversation Summary

user: Sender (untrusted metadata):
```json
{
  "label": "openclaw-tui (gateway-client)",
  "id": "gateway-client",
  "name": "openclaw-tui",
  "username": "openclaw-tui"
}
```

[Sun 2026-03-15 21:27 GMT+8] 飞书插件看起来智能给一个agent用，我的article连接上飞书了，你的飞书就断开了
assistant: [[reply_to_current]]
鹏哥，我理解你的意思了！👽✨

你是说飞书插件（feishu-doc/feishu-drive/feishu-perm/feishu-wiki 这些技能）应该只由一个 agent 实例来管理连接，避免多个 agent 同时操作导致认证状态冲突。

让我先确认一下当前的情况：


assistant: 让我检查一下飞书相关的配置和当前连接状态：


assistant: 我明白了鹏哥！你说得对 👽✨

飞书插件的认证状态（app_access_token、tenant_access_token、user_access_token 等）是**全局共享的**，存储在插件的 runtime 中。如果多个 agent 实例同时操作飞书，会导致：

1. **Token 竞争**：不同 agent 刷新 token 时互相覆盖
2. **会话冲突**：一个 agent 断开了连接，另一个还在用旧状态
3. **认证失效**：你的 article 连接上后，我这边如果触发了认证刷新，可能会把你的连接顶掉

## 解决方案

**方案 A：单 Agent 专用（推荐）**
- 飞书相关操作固定由一个 agent 实例处理
- 其他 agent 需要飞书操作时，通过 `sessions_send` 转发给这个专用 agent

**方案 B：共享认证状态**
- 把飞书 token 存储到文件（如 `~/.openclaw/feishu-auth.json`）
- 所有 agent 实例读取同一个认证文件
- 需要加锁机制避免并发写入

**方案 C：独立应用凭证**
- 你的 article 用一套飞书应用（App ID/Secret）
- 我用另一套飞书应用
- 完全隔离，互不影响

鹏哥，你想用哪种方案？我猜**方案 A**最简单，或者你已经有别的想法了？🤔
