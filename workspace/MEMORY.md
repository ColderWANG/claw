# MEMORY.md - 小七的长期记忆

## 鹏哥的偏好

### 搜索工具偏好
- **首选搜索工具**: GrokSearch MCP（不是 OpenClaw 内置的 web_search）
- **配置时间**: 2026-03-13
- **Grok API**: https://ai.huan666.de/v1
- **模型**: grok-4.1-fast
- **Tavily API**: 已配置

### 为什么用 GrokSearch
- 内置 web_search 的 grok provider 不支持自定义 baseUrl
- GrokSearch MCP 可以使用鹏哥自己的 API 镜像站
- 支持深度搜索 + 网页抓取 + 网站地图

### 如何使用
当鹏哥要求搜索任何信息时，使用：
```bash
mcporter call grok-search.web_search 'query="关键词", extra_sources=3'
```

## 重要配置

### MCP 配置
- 位置：`~/.mcporter/mcporter.json`
- 服务器：grok-search
- 类型：stdio (uvx)

## 编码工具偏好

### coding-agent 配置
- **默认 Agent**: Codex (OpenAI Codex CLI)
- **工作目录**: `/Users/whope/.openclaw/workspace/codingWork`
- **配置时间**: 2026-03-13
- **触发条件**: 写代码、开发功能、重构、PR review 等

### 使用策略
- 写代码/开发 → spawn Codex
- 简单修改 → 直接 edit
- 读代码 → 直接 read

## 技能管理

### 技能统一位置
- **位置**: `/Users/whope/.openclaw/workspace/skills/`
- **统一时间**: 2026-03-13
- **原因**: SkillHub 默认装这里，可 git 同步
- **已迁移技能**: groksearch, openclawmp, thescout, xhs-scraper

## 记忆系统架构

### 双层记忆系统（2026-03-14 配置完成）

#### 1. Self-Improvement Hook
- **功能**: 自动错误记录 + 学习追踪 + 24h 维护
- **位置**: `~/.openclaw/hooks/self-improvement/`
- **数据**: `~/.openclaw/workspace/.learnings/`

#### 2. Elite Longterm Memory (6 层)

| 层级 | 名称 | 组件 | 状态 | 说明 |
|------|------|------|------|------|
| 1 | HOT RAM | SESSION-STATE.md | ✅ | 活跃工作记忆，WAL 协议 |
| 2 | WARM STORE | LanceDB Vectors | ✅ | 语义搜索，自动召回 |
| 3 | COLD STORE | Git-Notes | ⚠️ | 结构化决策（可选） |
| 4 | CURATED | MEMORY.md + daily/ | ✅ | 人工整理长期记忆 |
| 5 | CLOUD | SuperMemory | ❌ | 跨设备同步（未启用） |
| 6 | AUTO | Mem0 | ❌ | 自动事实提取（未启用） |

### 向量搜索配置
- **Provider**: OpenAI (SiliconFlow)
- **模型**: BAAI/bge-m3
- **Base URL**: https://api.siliconflow.cn/v1
- **状态**: ✅ 已启用，自动触发
- **索引文件**: 3 个（MEMORY.md + 2 个 daily logs）
- **Chunks**: 7

### 自动任务
- **每日记忆整理**: 23:00 (Cron) — 整理 daily log、提炼经验、更新 MEMORY.md、刷新向量索引
- **Learnings 维护**: 06:00 (Cron, Python 脚本) — 去重合并、归档、淘汰、标记 promotion candidates
- **每周深度回顾**: 周日 11:00 (Cron) — 错误趋势分析、旧日志归档、MEMORY.md 审计、写周报
- **Skills 同步**: 02:00 (Cron)
- **Self-Improvement Hook**: 实时（bootstrap + message 时触发错误扫描和经验搜索）

### 消息处理流程
1. Gateway 接收 → 2. Hook bootstrap → 3. 加载 Context → 4. Hook preprocessed → 5. memory_search → 6. LLM → 7. 返回

### 使用指南
- **会话开始**: 自动加载 SESSION-STATE.md
- **对话中**: 自动 memory_search 注入相关记忆
- **WAL 协议**: 写状态 BEFORE 回复
- **每日 23:00**: 自动整理记忆

## 飞书配置

### 消息路由 (2026-03-15 修复)
- **问题**: binding 路由配置将私聊消息错误路由到 `article` agent
- **解决**: 清空 `bindings` 数组，所有飞书私聊默认使用 `main` agent
- **配置位置**: `~/.openclaw/openclaw.json` → `"bindings": []`
- **Bot open_id**: `ou_0a4e63851807bb89b2408450173929a5`
- **连接模式**: WebSocket

### 应用权限
- **App ID**: `cli_a9269ad31fb8dbc8`
- **缺失权限**: `contact:contact.base:readonly` 等 (不影响收发消息)
- **权限申请链接**: https://open.feishu.cn/app/cli_a9269ad31fb8dbc8/auth

## 工具错误经验 (已 Promote)

### ERR-20260314-F50 (Read 工具 - 路径验证)
- **问题**: 频繁出现 `ENOENT: no such file or directory` 错误
- **解决**: 读取文件前先用 `exec` 的 `ls` 确认文件存在
- **Promote 位置**: TOOLS.md → Tool Gotchas

### ERR-20260314-93Z (Exec 工具 - Host 限制)
- **问题**: `exec host not allowed (requested gateway)`
- **解决**: 不要指定 `host: "gateway"` 参数，使用默认 sandbox 执行环境
- **Promote 位置**: TOOLS.md → Tool Gotchas

### ERR-20260315-T7C (Node 环境)
- **问题**: `env: node: No such file or directory`
- **状态**: 待修复 - 系统 PATH 中缺少 node 命令
- **影响**: OpenClaw CLI 和 elite-memory reindex 无法运行
- **记录位置**: TOOLS.md → Tool Gotchas

### ERR-20260316-FDY (Edit 工具 - 精确匹配)
- **问题**: edit 工具要求 oldText 完全匹配文件内容
- **解决**: 先用 read 读取准确内容，再执行 edit；或用 write 整体重写
- **记录位置**: TOOLS.md → Tool Gotchas

### ERR-20260315-JU1 (sessions_spawn - thread 要求)
- **问题**: `mode="session" requires thread=true`
- **解决**: mode="session" 必须配合 thread=true；mode="run" 可用 thread=false
- **记录位置**: TOOLS.md → Tool Gotchas

### ERR-20260315-APR (sessions_send - 有效 sessionKey)
- **问题**: `No session found: feishu:user:ou_xxx`
- **解决**: 用 sessions_list 确认 session 存在；或使用通用 sessionKey 格式
- **记录位置**: TOOLS.md → Tool Gotchas

## 飞书多维表格同步问题 (2026-03-20)

### 错误现象
- HTTP 502 Bad Gateway（飞书 API 不稳定）
- SSL UNEXPECTED_EOF_WHILE_READING（网络连接中断）
- AttachFieldConvFail (code=1254069)（附件字段转换失败）

### 影响
- xhs-scraper 技能同步图片到飞书多维表格时频繁失败
- 需要增加重试机制和更健壮的错误处理

### 临时方案
- 使用 `--skip-images` 参数跳过图片上传，仅同步文本数据

---
_最后更新：2026-03-20_
