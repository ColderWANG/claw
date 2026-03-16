# OpenClaw 单次主会话 Token 分析

## 概览

- 会话: `agent:main:main`
- 模型: `bailian/kimi-k2.5`
- 分析方法: OpenClaw /context detail snapshot + latest non-/context user turn before snapshot
- 估算口径: chars / 4, rounded up (matches OpenClaw context report)
- 精确账单 token: 不可用

| 项目 | 当前值 |
| --- | ---: |
| System prompt 固定成本 | 9,096 tok |
| Project Context | 4,035 tok |
| Skills 列表 | 2,564 tok |
| Tool schema JSON | 1,987 tok |
| Tool 摘要文本 | 495 tok |
| 已知固定来源合计 | 8,918 tok |
| 固定提示剩余脚手架 | 178 tok |

## 固定系统层

- Skills 快照校验: 通过
  - sessions.json skillsSnapshot.prompt = 10,258 chars (~2,565 tok)
  - /context detail skills list = 10,256 chars (~2,564 tok)
  - 差异: 2 chars / 1 tok
- Project Context 文件合计: 3,872 tok
- Project Context 剩余非文件开销: 163 tok

| 来源 | 估算 token | 占 system prompt 比例 |
| --- | ---: | ---: |
| Skills list | 2,564 | 28.2% |
| Tool schemas JSON | 1,987 | 21.8% |
| AGENTS.md | 1,953 | 21.5% |
| SOUL.md | 557 | 6.1% |
| Tool summary text | 495 | 5.4% |
| BOOTSTRAP.md | 363 | 4.0% |
| TOOLS.md | 263 | 2.9% |
| MEMORY.md | 251 | 2.8% |
| undefined #1 | 154 | 1.7% |
| undefined #2 | 154 | 1.7% |

### 注入文件

| 文件 | injected tok | 备注 |
| --- | ---: | --- |
| AGENTS.md | 1,953 | OK |
| SOUL.md | 557 | OK |
| BOOTSTRAP.md | 363 | OK |
| TOOLS.md | 263 | OK |
| MEMORY.md | 251 | OK |
| undefined | 154 | 可疑匿名 bootstrap 项；建议排查 hook/上下文报告映射 |
| undefined | 154 | 可疑匿名 bootstrap 项；建议排查 hook/上下文报告映射 |
| USER.md | 78 | OK |
| IDENTITY.md | 57 | OK |
| HEARTBEAT.md | 42 | OK |

### Skills 最重项

- coding-agent: 208 tok
- skill-creator: 190 tok
- self-improvement: 161 tok
- ontology: 150 tok
- github: 143 tok
- gh-issues: 127 tok
- healthcheck: 123 tok
- model-usage: 112 tok
- clawhub: 108 tok
- weather: 104 tok

### Tools 最重项

Schema:
- sessions_spawn: 295 tok
- exec: 272 tok
- process: 241 tok
- web_search: 192 tok
- cron: 173 tok
- edit: 148 tok
- read: 98 tok
- web_fetch: 94 tok

Summary:
- cron: 673 tok
- memory_search: 84 tok
- read: 75 tok
- image: 65 tok
- session_status: 52 tok
- sessions_spawn: 50 tok
- exec: 46 tok
- memory_get: 38 tok

## 运行时输入层

- 取样轮次: 最近一个非 `/context` 用户请求
- 用户输入: 53 tok
- Assistant tool calls: 983 tok (23 calls)
- Tool results: 17,744 tok (22 results)
- Assistant 可见文本回复: 94 tok
- 该轮估算总量: 18,874 tok

```text
Sender (untrusted metadata):
```json
{
  "label": "openclaw-tui (gateway-client)",
  "id": "gateway-client",
  "name": "openclaw-tui",
```

## 为什么拿不到精确账单 token

- 当前会话 JSONL 中大多数 provider `usage` 字段是 `0` 或 `unknown`。
- `openclaw status` 里该会话也是 `unknown/262k (?%)`，说明 Gateway 没把 provider 侧精确 usage 持久化到会话摘要。
- `/context detail` 给的是 OpenClaw 自身上下文体积估算，不是模型供应商账单值。
- 因此本报告采用 OpenClaw 同口径估算，误差主要来自语言分布、JSON/tool call 编码差异，以及不同 provider tokenizer 差异。

## 优化建议

| 优先级 | 建议 | 预估节省 | 风险 |
| --- | --- | ---: | --- |
| P1 | 精简 AGENTS.md，把说明性内容迁出主注入文件，只保留高频规则和不可替代约束。 | 586-1074 tok / turn | low |
| P1 | 压缩 skills 列表，优先缩短或按需化这些重项：coding-agent, skill-creator, self-improvement, ontology, github, gh-issues。 | 500-1,000 tok / turn | low |
| P1 | 定位并去重两个 undefined bootstrap 项，优先排查虚拟 bootstrap 文件的展示/映射异常。 | 308 tok / turn | low |
| P2 | 为主会话缩小工具暴露面，优先考虑把 sessions_spawn, exec, process, web_search 从默认 profile 中拆出去。 | 300-900 tok / turn | medium |
| P2 | 把 BOOTSTRAP.md 改成一次性初始化后归档，或改成更短的稳定版 bootstrap note。 | 363 tok / turn | medium |
| P3 | 把 MEMORY.md 改为摘要索引页，详细长期记忆改为按需 memory_search / memory_get 读取。 | 126-251 tok / turn | high |
| P3 | 如果主会话长期以分析/编码为主，考虑拆分 profile，让 cron / sessions_spawn / exec-heavy 工具只在需要时进入上下文。 | 200-700 tok / turn | high |

### 立即值得做的前 3 项

- 精简 AGENTS.md，把说明性内容迁出主注入文件，只保留高频规则和不可替代约束。 预计可省 586-1074 tok / turn。
- 压缩 skills 列表，优先缩短或按需化这些重项：coding-agent, skill-creator, self-improvement, ontology, github, gh-issues。 预计可省 500-1,000 tok / turn。
- 定位并去重两个 undefined bootstrap 项，优先排查虚拟 bootstrap 文件的展示/映射异常。 预计可省 308 tok / turn。

## 结论

当前主会话单轮最大的固定成本不是用户消息，而是系统注入层：9,096 tok 固定开销里，技能列表、工具 schema、AGENTS.md 三项已经占掉绝大多数。
