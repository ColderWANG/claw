---
name: self-improvement
description: "Auto-search past learnings, inject reminders, backfill tool failures, and track recurrence"
metadata: {"openclaw":{"emoji":"🧠","events":["agent:bootstrap","message:preprocessed"]}}
---

# Self-Improvement Hook

自动搜索经验、注入提醒、回填工具错误、追踪复现。

> **维护职责已迁移**：文件维护（去重/归档/淘汰/promote）由 cron 定时任务 `learnings-maintenance` (06:00) 执行，不再在 bootstrap 中触发。

## What It Does

### 1. Bootstrap (`agent:bootstrap`)
- **注入提醒**: 添加 `SELF_IMPROVEMENT_REMINDER.md` 到 bootstrap context
- **扫描错误**: 回扫 session transcript，自动记录未记录的工具错误（含复现追踪）
- **注入经验**: 读取 `.learnings/` 最近条目，注入 `RECENT_LEARNINGS.md` 虚拟文件

### 2. Message Preprocessed (`message:preprocessed`)
- **扫描错误**: 回扫 transcript 补录新错误
- **关键词搜索**: 从用户消息提取关键词，搜索历史经验，将相关条目注入消息上下文

### 3. 复现追踪
- 新错误先检查是否已有同 pattern 的条目
- 已有则更新 `Recurrence-Count` 和 `Last-Seen`，不新建条目
- 复现 >= 3 次的条目自动标记为 Promotion Candidate

## Auto-Maintenance (via Cron)

维护已迁移到 cron 定时任务，由 Python 脚本执行：

| Task | Cron | 脚本/方式 |
|------|------|-----------|
| 去重/归档/淘汰/promote | 06:00 daily | `scripts/learnings_maintenance.py` |
| 每日记忆整理 | 23:00 daily | systemEvent prompt |
| 每周深度回顾 | 周日 11:00 | systemEvent prompt |

## Files

| File | Purpose |
|------|---------|
| `handler.js` | 所有逻辑的单文件实现 |
| `HOOK.md` | Hook 元数据和文档 |

## Data Locations

- 错误日志: `~/.openclaw/workspace/.learnings/ERRORS.md`
- 学习记录: `~/.openclaw/workspace/.learnings/LEARNINGS.md`
- 功能请求: `~/.openclaw/workspace/.learnings/FEATURE_REQUESTS.md`
- 状态文件: `~/.openclaw/workspace/.learnings/.self-improvement-state.json`
- 维护备份: `~/.openclaw/workspace/.learnings/.backup/`
- Debug 日志: `~/.openclaw-hook-debug.log`

## Configuration

无需额外配置。启用:

```bash
openclaw hooks enable self-improvement
```
