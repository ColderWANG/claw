# Session: 2026-03-15 13:09:56 UTC

- **Session Key**: agent:main:main
- **Session ID**: 0264ae21-a88e-4f0c-949f-19106d2165cf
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

[Sun 2026-03-15 20:56 GMT+8] 怎么添加一个subagent
assistant: 鹏哥，添加 subagent 是用 `sessions_spawn` 工具哦～ 👽✨

## 基本用法

```javascript
sessions_spawn({
  task: "你要 subagent 做的任务",
  runtime: "subagent",  // 或 "acp" (Codex/Claude Code)
  mode: "run",          // "run" 一次性 | "session" 持久会话
  label: "给这个 agent 起个名字",
  timeoutSeconds: 300,  // 超时时间（可选）
  model: "模型名"       // 指定模型（可选）
})
```

## 常见场景

### 1️⃣ 一次性任务（mode: "run"）
```javascript
sessions_spawn({
  task: "帮我搜索最新的 AI 新闻并总结",
  runtime: "subagent",
  mode: "run",
  label: "新闻搜索员"
})
```

### 2️⃣ 持久会话（mode: "session"）
```javascript
sessions_spawn({
  task: "你是一个代码审查助手，帮我 review PR",
  runtime: "subagent",
  mode: "session",
  label: "Code Reviewer"
})
```

### 3️⃣ 使用 Codex/Claude Code（ACP）
```javascript
sessions_spawn({
  task: "帮我写一个 Python 脚本处理 CSV 文件",
  runtime: "acp",
  agentId: "codex",     // 或 "claude-code"
  mode: "run",
  cwd: "/Users/whope/.openclaw/workspace/codingWork"
})
```

## 接收结果

spawn 之后，用 `sessions_yield()` 结束当前回合，subagent 的结果会自动作为下一条消息返回给你～

## 管理 subagents

- 查看：`subagents(action: "list")`
- 指导：`subagents(action: "steer", target: "agent 名", message: "新指令")`
- 终止：`subagents(action: "kill", target: "agent 名")`

需要我帮你 spawn 一个 subagent 吗？🚀
