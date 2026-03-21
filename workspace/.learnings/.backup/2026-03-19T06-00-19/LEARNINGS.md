

# LEARNINGS.md - 学习记录

记录纠正、知识缺口和最佳实践。

## 格式模板

```markdown
## [LRN-YYYYMMDD-XXX] category

**Logged**: ISO-8601 timestamp
**Priority**: low | medium | high | critical
**Status**: pending
**Area**: frontend | backend | infra | tests | docs | config

### Summary
一句话描述学到了什么

### Details
完整上下文：发生了什么、哪里错了、正确的是什么

### Suggested Action
具体的修复或改进建议

### Metadata
- Source: conversation | error | user_feedback
- Related Files: path/to/file.ext
- Tags: tag1, tag2
- See Also: LRN-20250110-001 (if related)
- Pattern-Key: simplify.dead_code | harden.input_validation (optional)
- Recurrence-Count: 1 (optional)
- First-Seen: 2025-01-15 (optional)
- Last-Seen: 2025-01-15 (optional)

---
```

## 学习记录

## [LRN-20260317-001] Self-Improvement Hook 模板渲染问题

**Logged**: 2026-03-17T23:00:00+08:00
**Priority**: high
**Status**: pending
**Area**: infra

### Summary
Self-improvement hook 的 handler.js 中模板变量未正确渲染，导致 ERRORS.md 中出现占位符文本

### Details
在 ERRORS.md 中发现多个条目包含未替换的模板变量：
- ERR-20260314-EHP: 包含 `${item.toolName}` 等占位符
- ERR-20260316-RN2: 包含"简要描述什么失败了"等中文占位符

根本原因：handler.js 中的模板渲染逻辑存在问题，可能是：
1. 模板变量名不匹配
2. 渲染时机错误（在数据准备好之前就渲染了）
3. 某些错误类型缺少必要的数据字段

### Suggested Action
1. 检查 /Users/whope/.openclaw/hooks/self-improvement/handler.js 的模板渲染逻辑
2. 确保所有模板变量在处理链中正确传递
3. 添加模板验证，防止未渲染的占位符写入文件
4. 清理 ERRORS.md 中已有的无效条目

### Metadata
- Source: error_analysis
- Related Files: /Users/whope/.openclaw/hooks/self-improvement/handler.js
- Tags: self-improvement, template, bug
- See Also: ERR-20260314-EHP, ERR-20260316-RN2

---
