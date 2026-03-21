# SESSION-STATE.md — Active Working Memory

This file is the agent's "RAM" — survives compaction, restarts, distractions.
Chat history is a BUFFER. This file is STORAGE.

## Current Task
- [x] 执行 23:00 每日记忆整理（2026-03-20）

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
- [ ] 执行 elite-memory reindex 刷新 LanceDB 索引 (需要 node 环境)

## Completed Actions (2026-03-20)
- [x] 创建今日 daily log (2026-03-20.md)
- [x] 检查 Promotion Candidates（今日错误均为首次出现，暂不需 promote）
- [x] 更新 MEMORY.md（添加飞书多维表格同步问题）
- [x] 清理 SESSION-STATE.md
- [ ] 向量索引更新 (跳过，等待 node 环境修复)

## Completed Actions (2026-03-19)
- [x] 创建今日 daily log (2026-03-19.md)
- [x] 提炼 3 个新经验到 LEARNINGS.md (Edit 精确匹配、sessions_spawn thread、sessions_send sessionKey)
- [x] Promote 经验到 TOOLS.md → Tool Gotchas
- [x] 更新 MEMORY.md (添加 4 个新工具错误经验，共 148 行)
- [x] 清理 SESSION-STATE.md
- [ ] 向量索引更新 (跳过，等待 node 环境修复)

## Completed Actions (2026-03-18)
- [x] 创建今日 daily log (2026-03-18.md)
- [x] 知识图谱维护：删除小红书项目 → 每日上班提醒 的 has_task 关系
- [x] 飞书问题排查 (502 错误，待观察)
- [x] 定时任务检查 (learnings-maintenance 超时待修复)
- [x] 更新 SESSION-STATE.md

## Blockers
- **Node.js 缺失**: 系统 PATH 中找不到 node 命令，影响 CLI 工具和 elite-memory reindex
- **Self-Improvement Hook 模板问题**: ERR-20260314-EHP 和 ERR-20260316-RN2 显示模板变量未正确渲染

## Session Notes
- Daily memory review completed at 23:00 (2026-03-19)
- 向量索引更新跳过（等待 node 环境修复）
- TOOLS.md 新增 3 条 Tool Gotchas

---
*Last updated: 2026-03-20T23:00:00+08:00*

## WAL Protocol Reminder
**Write BEFORE responding:**
- User states preference → Write here first → Then respond
- User makes decision → Write here first → Then respond
- User gives deadline → Write here first → Then respond
- User corrects you → Write here first → Then respond
