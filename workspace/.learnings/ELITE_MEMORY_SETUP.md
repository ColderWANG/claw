# Elite Longterm Memory 配置记录

## 配置时间
2026-03-14

## 6 层记忆系统状态

### Layer 1: HOT RAM (SESSION-STATE.md) ✅
- **位置**: ~/.openclaw/workspace/SESSION-STATE.md
- **状态**: 已配置
- **内容**: 当前任务、关键上下文、最近决策、待办事项
- **更新规则**: WAL 协议（Write Before Responding）

### Layer 2: WARM STORE (LanceDB Vectors) ✅
- **位置**: ~/.openclaw/memory/main.sqlite
- **状态**: 已启用
- **配置**:
  - Provider: OpenAI (SiliconFlow)
  - Model: BAAI/bge-m3
  - Base URL: https://api.siliconflow.cn/v1
- **索引文件**: 3 个（MEMORY.md, memory/2026-03-14.md, memory/2026-03-13-autorecall-config.md）
- **Chunks**: 7

### Layer 3: COLD STORE (Git-Notes) ⚠️
- **位置**: Git notes in ~/.openclaw/workspace
- **状态**: Git 已初始化，但未配置 git-notes-memory 脚本
- **待办**: 需要安装 git-notes-memory 技能或手动配置

### Layer 4: CURATED ARCHIVE (MEMORY.md + daily/) ✅
- **MEMORY.md**: ~/.openclaw/workspace/MEMORY.md (69 lines, 2.1KB)
- **Daily logs**: ~/.openclaw/workspace/memory/ (6 files)
- **状态**: 正常运行

### Layer 5: CLOUD BACKUP (SuperMemory) ❌
- **状态**: 未配置（可选）
- **原因**: 不需要跨设备同步

### Layer 6: AUTO-EXTRACTION (Mem0) ❌
- **状态**: 未安装
- **原因**: 需要额外 API key，暂时不需要自动提取

## 当前配置总结

| 层级 | 组件 | 状态 |
|------|------|------|
| 1 | SESSION-STATE.md | ✅ |
| 2 | LanceDB | ✅ |
| 3 | Git-Notes | ⚠️ (可选) |
| 4 | MEMORY.md + daily/ | ✅ |
| 5 | SuperMemory | ❌ (可选) |
| 6 | Mem0 | ❌ (可选) |

## 已启用功能

1. **自动记忆搜索**: 每次会话自动搜索相关记忆
2. **每日记忆整理**: Cron 定时任务 23:00 触发
3. **Self-Improvement Hook**: 自动错误记录和学习追踪
4. **WAL 协议**: SESSION-STATE.md 实时更新

## 待配置（可选）

- [ ] Git-Notes 知识图谱（如果需要结构化决策记录）
- [ ] Mem0 自动事实提取（如果需要自动提取对话中的事实）
- [ ] SuperMemory 云备份（如果需要跨设备同步）

## 使用指南

### 日常使用
1. **会话开始**: 自动加载 SESSION-STATE.md 和 MEMORY.md
2. **对话中**: 自动 memory_search 注入相关上下文
3. **会话结束**: 更新 SESSION-STATE.md（WAL 协议）
4. **每日 23:00**: 自动整理 Daily Log

### 手动操作
```bash
# 检查记忆系统状态
cd ~/.openclaw/workspace
node ~/.openclaw/workspace/skills/elite-longterm-memory/bin/elite-memory.js status

# 创建今日日志
node ~/.openclaw/workspace/skills/elite-longterm-memory/bin/elite-memory.js today

# 搜索记忆（自动触发）
memory_search query="关键词" maxResults=5
```

---
*配置完成时间: 2026-03-14*
