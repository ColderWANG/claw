# ERRORS.md - 错误记录

记录命令失败和异常。

## 格式模板

```markdown
## [ERR-YYYYMMDD-XXX] skill_or_command_name

**Logged**: ISO-8601 timestamp
**Priority**: high
**Status**: pending
**Area**: frontend | backend | infra | tests | docs | config

### Summary
简要描述什么失败了

### Error
```
实际错误信息或输出
```

### Context
- 尝试的命令/操作
- 使用的输入或参数
- 相关环境细节

### Suggested Fix
如果可识别，可能的解决方案

### Metadata
- Reproducible: yes | no | unknown
- Related Files: path/to/file.ext
- See Also: ERR-20250110-001 (if recurring)

---
```

## 错误记录

## [ERR-20260314-9OK] exec

**Logged**: 2026-03-14T20:35:59.378+08:00
**Priority**: high
**Status**: pending
**Area**: infra

### Summary
Tool execution failed: exec

### Error
```
Error: Config validation failed: agents.defaults: Unrecognized key: "timezone"

(Command exited with code 1)
```

### Context
- Tool: exec
- Parameters: {
  "command": "openclaw config set agents.defaults.timezone Asia/Shanghai 2>&1"
}
- Session: agent:main:main
- Tool Call ID: call_650662599e504aa1a00b75a8

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: 337ca525d6006098

---
