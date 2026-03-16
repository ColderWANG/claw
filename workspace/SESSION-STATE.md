# SESSION-STATE.md — Active Working Memory

This file is the agent's "RAM" — survives compaction, restarts, distractions.
Chat history is a BUFFER. This file is STORAGE.

## Current Task
[None]

## Key Context
- **User**: 鹏哥 (Peng Ge)
- **Timezone**: Asia/Shanghai (GMT+8)
- **Role**: 小七 (Xiao Qi) - 外星人 AI 助手

### Active Configurations
- **Search**: GrokSearch MCP (preferred over built-in web_search)
- **Coding Agent**: Codex @ workspace/codingWork
- **Memory System**: Elite Longterm Memory (6 layers) + Self-Improvement Hook
- **Skills Location**: ~/.openclaw/workspace/skills/

### Recent Decisions
- [2026-03-13] Migrated all skills to workspace/skills/
- [2026-03-13] Enabled self-improvement hook
- [2026-03-13] Initialized ontology knowledge graph
- [2026-03-14] Installed elite-longterm-memory
- [2026-03-14] Configured LanceDB with SiliconFlow BAAI/bge-m3
- [2026-03-14] Removed "清理重复记忆" cron job (rely on hook auto-maintenance)
- **[2026-03-15]** 清空飞书 binding 路由，所有私聊默认使用 main agent
- **[2026-03-15]** 修复飞书消息接收问题 (Gateway 重启)

## Pending Actions
- [ ] 修复 node 环境问题 (env: node: No such file or directory)
- [ ] 执行 elite-memory reindex 刷新 LanceDB 索引
- [ ] 处理 ERRORS.md 中 promotion candidates (复现 >= 3 次的错误)

## Blockers
- **Node.js 缺失**: 系统 PATH 中找不到 node 命令，影响 CLI 工具和 elite-memory reindex

## Session Notes
- Last updated: 2026-03-15
- Daily memory review completed at 23:00

---
*Last updated: 2026-03-15T23:00:00+08:00*

## WAL Protocol Reminder
**Write BEFORE responding:**
- User states preference → Write here first → Then respond
- User makes decision → Write here first → Then respond
- User gives deadline → Write here first → Then respond
- User corrects you → Write here first → Then respond
