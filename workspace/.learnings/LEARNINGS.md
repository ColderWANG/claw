

# LEARNINGS.md - 学习记录

记录纠正、知识缺口和最佳实践。

## 格式模板

```markdown
## [LRN-YYYYMMDD-XXX] category

**Logged**: ISO-8601 timestamp
**Priority**: low | medium | high | critical
**Status**: pending
**Area**: frontend | backend | infra | tests | docs | config

### Summary
一句话描述学到了什么

### Details
完整上下文：发生了什么、哪里错了、正确的是什么

### Suggested Action
具体的修复或改进建议

### Metadata
- Source: conversation | error | user_feedback
- Related Files: path/to/file.ext
- Tags: tag1, tag2
- See Also: LRN-20250110-001 (if related)
- Pattern-Key: simplify.dead_code | harden.input_validation (optional)
- Recurrence-Count: 1 (optional)
- First-Seen: 2025-01-15 (optional)
- Last-Seen: 2025-01-15 (optional)

---
```

## 学习记录

## [LRN-20260317-001] Self-Improvement Hook 模板渲染问题

**Logged**: 2026-03-17T23:00:00+08:00
**Priority**: high
**Status**: pending
**Area**: infra

### Summary
Self-improvement hook 的 handler.js 中模板变量未正确渲染，导致 ERRORS.md 中出现占位符文本

### Details
在 ERRORS.md 中发现多个条目包含未替换的模板变量：
- ERR-20260314-EHP: 包含 `${item.toolName}` 等占位符
- ERR-20260316-RN2: 包含"简要描述什么失败了"等中文占位符

根本原因：handler.js 中的模板渲染逻辑存在问题，可能是：
1. 模板变量名不匹配
2. 渲染时机错误（在数据准备好之前就渲染了）
3. 某些错误类型缺少必要的数据字段

### Suggested Action
1. 检查 /Users/whope/.openclaw/hooks/self-improvement/handler.js 的模板渲染逻辑
2. 确保所有模板变量在处理链中正确传递
3. 添加模板验证，防止未渲染的占位符写入文件
4. 清理 ERRORS.md 中已有的无效条目

### Metadata
- Source: error_analysis
- Related Files: /Users/whope/.openclaw/hooks/self-improvement/handler.js
- Tags: self-improvement, template, bug
- See Also: ERR-20260314-EHP, ERR-20260316-RN2

---

## [LRN-20260319-001] Edit 工具精确匹配要求

**Logged**: 2026-03-19T23:00:00+08:00
**Priority**: high
**Status**: promoted
**Area**: config

### Summary
edit 工具要求 oldText 必须与文件内容完全匹配（包括所有空白字符和换行），否则失败

### Details
错误 ERR-20260316-FDY 复现 7 次：
- 错误信息：`Could not find the exact text in ... The old text must match exactly including all whitespace and newlines.`
- 常见原因：
  1. oldText 中的空格/换行与实际文件不一致
  2. 文件在编辑过程中被其他操作修改
  3. 使用了不完整的文本片段

### Suggested Action
使用 edit 工具前：
1. 先用 read 工具读取目标文件的准确内容
2. 复制要替换的文本时确保完全一致（包括缩进、空行）
3. 对于频繁变动的文件，考虑使用更小的替换片段
4. 或使用 write 工具整体重写文件（适用于小文件）

### Metadata
- Source: error_analysis
- Related Files: TOOLS.md
- Tags: edit, tool-gotcha
- Pattern-Key: tool.edit.exact-match
- Recurrence-Count: 7
- First-Seen: 2026-03-15
- Last-Seen: 2026-03-18

---

## [LRN-20260319-002] sessions_spawn 的 thread 要求

**Logged**: 2026-03-19T23:00:00+08:00
**Priority**: high
**Status**: promoted
**Area**: infra

### Summary
使用 sessions_spawn 时，mode="session" 必须配合 thread=true，否则报错

### Details
错误 ERR-20260315-JU1 复现 4 次：
- 错误信息：`mode="session" requires thread=true so the subagent can stay bound to a thread.`
- 场景：创建持久性子 agent 时忘记设置 thread=true
- 正确用法：
  ```javascript
  sessions_spawn({
    mode: "session",  // 持久模式
    thread: true,     // 必须为 true
    runtime: "subagent",
    // ...
  })
  ```

### Suggested Action
spawn 子 agent 时的规则：
- `mode="run"` + `thread=false` → 一次性任务，不绑定线程
- `mode="session"` + `thread=true` → 持久会话，绑定到 Discord/飞书线程
- Discord/飞书场景下创建持久子 agent 必须用 `thread: true`

### Metadata
- Source: error_analysis
- Related Files: TOOLS.md
- Tags: sessions_spawn, subagent, thread
- Pattern-Key: tool.sessions_spawn.thread-requirement
- Recurrence-Count: 4
- First-Seen: 2026-03-15
- Last-Seen: 2026-03-15

---

## [LRN-20260319-003] sessions_send 需要有效 sessionKey

**Logged**: 2026-03-19T23:00:00+08:00
**Priority**: medium
**Status**: promoted
**Area**: infra

### Summary
使用 sessions_send 前需确保目标 sessionKey 存在，否则报错

### Details
错误 ERR-20260315-APR 复现 4 次：
- 错误信息：`No session found: feishu:user:ou_xxx`
- 场景：尝试发送消息到已重置或不存在的 session
- 原因：飞书 session 在用户 reset 或长时间不活动后会被清理

### Suggested Action
使用 sessions_send 前：
1. 用 sessions_list 确认目标 session 存在
2. 或使用 sessionKey 的通用格式（如 `agent:main:feishu:direct:<user_id>`）
3. 捕获错误并 gracefully 降级（如改为直接回复当前消息）

### Metadata
- Source: error_analysis
- Related Files: TOOLS.md
- Tags: sessions_send, session-management
- Pattern-Key: tool.sessions_send.valid-session
- Recurrence-Count: 4
- First-Seen: 2026-03-15
- Last-Seen: 2026-03-15

---
