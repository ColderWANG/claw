# OpenClaw 主会话压缩后验证

## 实测结果

基于压缩后的一次 `/context detail` live probe：

| 项目 | 压缩前 | 压缩后 | 变化 |
| --- | ---: | ---: | ---: |
| System prompt | ~9,096 tok | ~7,443 tok | -1,653 tok |
| Project Context | ~4,035 tok | ~2,527 tok | -1,508 tok |
| `AGENTS.md` | ~1,953 tok | ~606 tok | -1,347 tok |
| `SELF_IMPROVEMENT_REMINDER` 重复项 | 2 份 | 1 份 | -154 tok |

说明：

- `AGENTS.md` 与重复 reminder 去重已经在 live probe 中生效。
- skills 描述的压缩和 `skillhub-preference` 的禁用已经写入配置/skill 文件。
- 当前长生命周期主会话仍复用了旧的 skills snapshot，所以 skills 列表的 token 体积还没有在这次 probe 里下降。
- skills 相关变更会在下一次新会话或 skills snapshot 刷新后体现。

## 已落地的压缩动作

1. 把 `AGENTS.md` 改成更短的操作手册版，保留启动、记忆、安全、群聊、工具、心跳等核心规则。
2. 缩短工作区 skills 的 frontmatter 描述：
   - `find-skills`
   - `ontology`
   - `self-improvement`
   - `model-usage`
   - `skillhub-preference`
3. 将 `skillhub-preference` 显式禁用，避免继续进入自动注入列表。
4. 为 self-improvement reminder 注入加去重保护，避免同一路径被重复 push。

## 下一步建议

- 开一个新主会话后再跑一次 `/context detail`，确认 skills 列表 token 也降下来了。
- 如果要继续压，优先处理 `coding-agent`、`skill-creator`、`github`、`gh-issues` 这几个重型 bundled skill。
