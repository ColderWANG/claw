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

---

Add whatever helps you do your job. This is your cheat sheet.
