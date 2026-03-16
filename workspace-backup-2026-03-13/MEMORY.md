# MEMORY.md - 长期记忆

这里记录重要的、值得长期保留的信息。

---

## 关于鹏哥

- **称呼**: 鹏哥
- **时区**: Asia/Shanghai (GMT+8)
- **交流语言**: 中文
- **给我的名字**: 七仔（来自《长江七号》的外星人角色）

## 工作偏好

- **飞书机器人**: 使用 pairing 模式，需订阅 `im.message.receive_v1` 事件
- **网页搜索**: 优先使用 `web_fetch` 抓取网页内容，不依赖 Brave Search API
- **小红书文案**: 使用 TheWriter subagent (deepseek/deepseek-reasoner) 来创作和改写小红书文案
  - 调用方式：`sessions_spawn(runtime="subagent", agentId="thewriter", task="...")`
  - 规则文件：`~/.openclaw/workspace-thewriter/memory/xiaohongshu-rules.md`
  - 所有敏感词规避、合规要求都在规则文件里
  - **文案改写统一交给 thewriter**，Auto-Redbook-Skills 只负责渲染图片 + 发布

---

## 会话启动时读取的文件

每次与鹏哥对话前，我会自动读取以下文件：

| 顺序 | 文件 | 用途 |
|------|------|------|
| 1 | `SOUL.md` | 我的身份和性格设定 |
| 2 | `USER.md` | 鹏哥的基本信息和偏好 |
| 3 | `MEMORY.md` | 长期记忆索引（本文件） |
| 4 | `memory/YYYY-MM-DD.md` | 今日和昨日的对话日志 |
| 5 | `AGENTS.md` | 工作空间规则和记忆系统说明 |

## 记忆文件层级

| 层级 | 文件 | 用途 |
|------|------|------|
| 索引层 | `MEMORY.md` | 核心信息和记忆索引 |
| 项目层 | `memory/projects.md` | 各项目当前状态与待办 |
| 教训层 | `memory/lessons.md` | 踩过的坑和经验总结 |
| 日志层 | `memory/YYYY-MM-DD.md` | 每日对话记录 |

---

*持续更新中...*
