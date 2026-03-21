# TOOLS.md - Local Notes

Skills define _how_ tools work. This file is for _your_ specifics — the stuff that's unique to your setup.

## What Goes Here

Things like:

- Camera names and locations
- SSH hosts and aliases
- Preferred voices for TTS
- Speaker/room names
- Device nicknames
- Anything environment-specific

## Examples

```markdown
### Cameras

- living-room → Main area, 180° wide angle
- front-door → Entrance, motion-triggered

### SSH

- home-server → 192.168.1.100, user: admin

### TTS

- Preferred voice: "Nova" (warm, slightly British)
- Default speaker: Kitchen HomePod
```

## Why Separate?

Skills are shared. Your setup is yours. Keeping them apart means you can update skills without losing your notes, and share skills without leaking your infrastructure.

---

## Coding Agent

- **Default Agent**: Codex (OpenAI Codex CLI)
- **Work Directory**: `/Users/whope/.openclaw/workspace/codingWork`
- **Permission Mode**: bypassPermissions (auto-approve safe ops)

---

## Tool Gotchas (来自错误经验)

### Exec 工具 - Host 限制
**问题**: `exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow)`
**解决**: 不要指定 `host: "gateway"` 参数，使用默认 sandbox 执行环境

### Read 工具 - 路径验证
**问题**: 频繁出现 `ENOENT: no such file or directory` 错误
**解决**: 
- 读取文件前先用 `exec` 的 `ls` 确认文件存在
- 技能文件路径：`~/.openclaw/workspace/skills/<skill-name>/SKILL.md`
- 不要假设 `/opt/homebrew/lib/node_modules/openclaw/skills/` 路径存在

### Node 环境
**问题**: `env: node: No such file or directory`
**状态**: 待修复 - 系统 PATH 中缺少 node 命令
**影响**: 
- OpenClaw CLI 无法执行
- elite-memory reindex 无法运行
**临时方案**: Gateway 进程使用内置 node 运行时，不影响已启动的服务

### Edit 工具 - 精确匹配要求
**问题**: `Could not find the exact text in ... The old text must match exactly including all whitespace and newlines.`
**原因**: oldText 与文件内容不完全一致（空格、换行、缩进）
**解决**: 
- 先用 read 工具读取目标文件的准确内容
- 复制要替换的文本时确保完全一致（包括缩进、空行）
- 对于频繁变动的文件，使用更小的替换片段
- 或直接用 write 工具整体重写文件（适用于小文件）

### sessions_spawn - thread 参数要求
**问题**: `mode="session" requires thread=true so the subagent can stay bound to a thread.`
**原因**: mode="session" 必须配合 thread=true 使用
**解决**: 
- `mode="run"` + `thread=false` → 一次性任务，不绑定线程
- `mode="session"` + `thread=true` → 持久会话，绑定到 Discord/飞书线程
- Discord/飞书场景下创建持久子 agent 必须用 `thread: true`

### sessions_send - 有效 sessionKey
**问题**: `No session found: feishu:user:ou_xxx`
**原因**: 目标 session 不存在（已被重置或清理）
**解决**: 
- 用 sessions_list 确认目标 session 存在
- 使用 sessionKey 的通用格式（如 `agent:main:feishu:direct:<user_id>`）
- 捕获错误并 gracefully 降级（如改为直接回复当前消息）

---

Add whatever helps you do your job. This is your cheat sheet.
