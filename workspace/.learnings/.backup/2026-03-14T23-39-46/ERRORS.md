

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

## [ERR-20260314-F50] read

**Logged**: 2026-03-14T22:20:03.478+08:00
**Priority**: high
**Status**: pending
**Area**: config

### Summary
Tool execution failed: read

### Error
```
ENOENT: no such file or directory, access '/opt/homebrew/lib/node_modules/openclaw/skills/self-improving-agent/SKILL.md'
```

### Context
- Tool: read
- Parameters: {
  "file_path": "/opt/homebrew/lib/node_modules/openclaw/skills/self-improving-agent/SKILL.md"
}
- Session: agent:main:main
- Tool Call ID: functions.read:0

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: 7fdea07df3686bca
- Recurrence-Count: 1
- First-Seen: 2026-03-14
- Last-Seen: 2026-03-14

---

## [ERR-20260314-3J0] read

**Logged**: 2026-03-14T22:21:54.919+08:00
**Priority**: high
**Status**: pending
**Area**: config

### Summary
Tool execution failed: read

### Error
```
#!/bin/bash
# Self-Improvement Error Detector Hook
# Triggers on PostToolUse for Bash to detect command failures
# Reads CLAUDE_TOOL_OUTPUT environment variable

set -e

# Check if tool output indicates an error
# CLAUDE_TOOL_OUTPUT contains the result of the tool execution
OUTPUT="${CLAUDE_TOOL_OUTPUT:-}"

# Patterns indicating errors (case-insensitive matching)
ERROR_PATTERNS=(
    "error:"
    "Error:"
    "ERROR:"
    "failed"
    "FAILED"
    "command not found"
    "No such file"
    "Permission denied"
    "fatal:"
    "Exception"
    "Traceback"
    "npm ERR!"
    "ModuleNotFoundError"
    "SyntaxError"
    "TypeError"
    "exit code"
    "non-zero"
)

# Check if output contains any error pattern
contains_error=false
for pattern in "${ERROR_PATTERNS[@]}"; do
    if [[ "$OUTPUT" == *"$pattern"* ]]; then
        contains_error=true
        break
    fi
done

# Only output reminder if error detected
if [ "$contains_error" = true ]; then
    cat << 'EOF'
<error-detected>
A command error was detected. Consider logging this to .learnings/ERRORS.md if:
- The error was unexpected or non-obvious
- It required investigation to resolve
- It might recur in similar contexts
- The solution could benefit future sessions

Use the self-improvement skill format: [ERR-YYYYMMDD-XXX]
</error-detected>
EOF
fi
```

### Context
- Tool: read
- Parameters: {
  "file_path": "/Users/whope/.openclaw/workspace/skills/self-improving-agent/scripts/error-detector.sh"
}
- Session: agent:main:main
- Tool Call ID: function.read:5

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: 188f3ca2dacada4a
- Recurrence-Count: 2
- First-Seen: 2026-03-14
- Last-Seen: 2026-03-14

---

## [ERR-20260314-00Z] read

**Logged**: 2026-03-14T22:22:04.670+08:00
**Priority**: high
**Status**: pending
**Area**: config

### Summary
Tool execution failed: read

### Error
```
/**
 * Self-Improvement Hook for OpenClaw
 *
 * 1. Injects a reminder during agent bootstrap
 * 2. Backfills unlogged tool failures by scanning the current session transcript
 *    on the next inbound message / bootstrap cycle
 */

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const REMINDER_CONTENT = `
## Self-Improvement Reminder

After completing tasks, evaluate if any learnings should be captured:

**Log when:**
- User corrects you → \`.learnings/LEARNINGS.md\`
- Command/operation fails → \`.learnings/ERRORS.md\`
- User wants missing capability → \`.learnings/FEATURE_REQUESTS.md\`
- You discover your knowledge was wrong → \`.learnings/LEARNINGS.md\`
- You find a better approach → \`.learnings/LEARNINGS.md\`

**Promote when pattern is proven:**
- Behavioral patterns → \`SOUL.md\`
- Workflow improvements → \`AGENTS.md\`
- Tool gotchas → \`TOOLS.md\`

Keep entries simple: date, title, what happened, what to do differently.
`.trim();

const MAX_TRANSCRIPT_BYTES = 5 * 1024 * 1024;
const MAX_PROCESSED_SIGNATURES = 500;

function debugLog(message, data) {
  try {
    const debugFile = path.join(process.env.HOME || '/tmp', '.openclaw-hook-debug.log');
    const timestamp = new Date().toISOString();
    const logEntry = `[${timestamp}] ${message}\n${data ? JSON.stringify(data, null, 2) : ''}\n\n`;
    fs.appendFileSync(debugFile, logEntry, 'utf8');
  } catch {
    // Ignore debug log failures.
  }
}

function safeReadJson(filePath) {
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch {
    return null;
  }
}

function resolveStateDir() {
  return process.env.OPENCLAW_STATE_DIR || path.join(process.env.HOME || '/tmp', '.openclaw');
}

function parseAgentIdFromSessionKey(sessionKey) {
  const match = /^agent:([^:]+):/.exec(sessionKey || '');
  return match ? match[1] : 'main';
}

function resolveWorkspaceDir(sessionKey) {
  const stateDir = resolveStateDir();
  const configPath = path.join(stateDir, 'openclaw.json');
  const cfg = safeReadJson(configPath);
  const agentId = parseAgentIdFromSessionKey(sessionKey);

  const agentList = Array.isArray(cfg?.agents?.list) ? cfg.agents.list : [];
  const agentEntry = agentList.find((entry) => entry && entry.id === agentId);
  if (typeof agentEntry?.workspace === 'string' && agentEntry.workspace.trim()) {
    return agentEntry.workspace.trim();
  }
  if (typeof cfg?.agents?.defaults?.workspace === 'string' && cfg.agents.defaults.workspace.trim()) {
    return cfg.agents.defaults.workspace.trim();
  }
  return path.join(stateDir, 'workspace');
}

function resolveSessionFile(sessionKey) {
  const stateDir = resolveStateDir();
  const agentId = parseAgentIdFromSessionKey(sessionKey);
  const sessionsDir = path.join(stateDir, 'agents', agentId, 'sessions');
  const storePath = path.join(sessionsDir, 'sessions.json');
  const store = safeReadJson(storePath);
  if (!store || typeof store !== 'object') {
    return null;
  }

  const entry = store[sessionKey];
  if (!entry || typeof entry !== 'object') {
    return null;
  }

  if (typeof entry.sessionFile === 'string' && fs.existsSync(entry.sessionFile)) {
    return entry.sessionFile;
  }
  if (typeof entry.sessionId === 'string') {
    const candidate = path.join(sessionsDir, `${entry.sessionId}.jsonl`);
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return null;
}

function inferArea(toolName) {
  if (toolName.includes('git') || toolName.includes('github')) return 'infra';
  if (toolName.includes('file') || toolName.includes('read') || toolName.includes('write')) return 'config';
  if (toolName.includes('exec') || toolName.includes('shell')) return 'infra';
  if (toolName.includes('web') || toolName.includes('http')) return 'backend';
  return 'unknown';
}

function generateErrorId() {
  const date = new Date().toISOString().slice(0, 10).replace(/-/g, '');
  const random = Math.random().toString(36).substring(2, 5).toUpperCase();
  return `ERR-${date}-${random}`;
}

function extractTextContent(content) {
  if (!Array.isArray(content)) {
    return '';
  }
  return content
    .filter((item) => item && typeof item === 'object' && item.type === 'text' && typeof item.text === 'string')
    .map((item) => item.text)
    .join('\n');
}

function parseToolErrorMessage(message) {
  const text = extractTextContent(message.content);
  const trimmed = text.trim();

  const fromDetails =
    (message.details && typeof message.details.error === 'string' && message.details.error) ||
    (message.details &&
      message.details.status === 'error' &&
      typeof message.details.aggregated === 'string' &&
      message.details.aggregated) ||
    null;
  if (fromDetails) {
    return fromDetails.trim();
  }

  if (!trimmed) {
    return null;
  }

  try {
    const parsed = JSON.parse(trimmed);
    if (parsed && typeof parsed === 'object') {
      if (typeof parsed.error === 'string' && parsed.error.trim()) {
        return parsed.error.trim();
      }
      if (typeof parsed.message === 'string' && parsed.message.trim()) {
        return parsed.message.trim();
      }
    }
  } catch {
    // Ignore JSON parse failures.
  }

  return trimmed;
}

function isToolErrorMessage(message) {
  if (!message || message.role !== 'toolResult') {
    return false;
  }

  if (message.details && message.details.status === 'error') {
    return true;
  }

  const text = extractTextContent(message.content);
  if (!text) {
    return false;
  }

  if (message.isError === true) {
    return true;
  }

  if (text.includes('Validation failed for tool')) {
    return true;
  }

  try {
    const parsed = JSON.parse(text);
    return parsed && typeof parsed === 'object' && parsed.status === 'error';
  } catch {
    return text.includes('ENOENT') || text.includes('Error:') || text.startsWith('Validation failed for tool');
  }
}

function buildToolCallMap(entries) {
  const map = new Map();
  for (const entry of entries) {
    if (entry?.type !== 'message' || entry?.message?.role !== 'assistant') {
      continue;
    }
    const content = Array.isArray(entry.message.content) ? entry.message.content : [];
    for (const block of content) {
      if (!block || typeof block !== 'object' || block.type !== 'toolCall' || typeof block.id !== 'string') {
        continue;
      }
      map.set(block.id, {
        toolName: typeof block.name === 'string' ? block.name : 'unknown',
        params: block.arguments ?? {},
      });
    }
  }
  return map;
}

function extractTranscriptErrors(sessionKey, sessionFile) {
  const stats = fs.statSync(sessionFile);
  if (stats.size > MAX_TRANSCRIPT_BYTES) {
    debugLog('Skipping transcript scan: file too large', { sessionKey, sessionFile, size: stats.size });
    return [];
  }

  const lines = fs
    .readFileSync(sessionFile, 'utf8')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
  const entries = lines
    .map((line) => {
      try {
        return JSON.parse(line);
      } catch {
        return null;
      }
    })
    .filter(Boolean);

  const toolCalls = buildToolCallMap(entries);
  const errors = [];

  for (const entry of entries) {
    if (entry.type !== 'message' || !isToolErrorMessage(entry.message)) {
      continue;
    }

    const message = entry.message;
    const toolCall = toolCalls.get(message.toolCallId);
    const toolName = message.toolName || toolCall?.toolName || 'unknown';
    const params = toolCall?.params || {};
    const errorMessage = parseToolErrorMessage(message);
    if (!errorMessage) {
      continue;
    }

    const signature = crypto
      .createHash('sha256')
      .update([sessionKey, message.toolCallId || '', toolName, errorMessage].join('|'))
      .digest('hex')
      .slice(0, 16);

    errors.push({
      signature,
      sessionKey,
      toolName,
      toolCallId: message.toolCallId || null,
      params,
      errorMessage,
      timestamp: message.timestamp || entry.timestamp || new Date().toISOString(),
    });
  }

  return errors;
}

function ensureLearningsFiles(workspaceDir) {
  const learningsDir = path.join(workspaceDir, '.learnings');
  const errorsFile = path.join(learningsDir, 'ERRORS.md');
  const stateFile = path.join(learningsDir, '.self-improvement-state.json');
  if (!fs.existsSync(learningsDir)) {
    fs.mkdirSync(learningsDir, { recursive: true });
  }
  if (!fs.existsSync(errorsFile)) {
    fs.writeFileSync(
      errorsFile,
      '# ERRORS.md - 错误记录\n\n记录命令失败和异常。\n\n## 错误记录\n\n',
      'utf8'
    );
  }
  return { errorsFile, stateFile };
}

function loadState(stateFile) {
  const parsed = safeReadJson(stateFile);
  if (parsed && Array.isArray(parsed.processedSignatures)) {
    return parsed;
  }
  return { processedSignatures: [] };
}

function saveState(stateFile, state) {
  fs.writeFileSync(stateFile, JSON.stringify(state, null, 2), 'utf8');
}

function appendErrorEntry(errorsFile, item) {
  const entry = `
## [${generateErrorId()}] ${item.toolName}

**Logged**: ${new Date(item.timestamp).toISOString()}
**Priority**: high
**Status**: pending
**Area**: ${inferArea(item.toolName)}

### Summary
Tool execution failed: ${item.toolName}

### Error
\`\`\`
${item.errorMessage}
\`\`\`

### Context
- Tool: ${item.toolName}
- Parameters: ${JSON.stringify(item.params, null, 2)}
- Session: ${item.sessionKey}
- Tool Call ID: ${item.toolCallId || 'unknown'}

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: ${item.signature}

---
`;
  fs.appendFileSync(errorsFile, entry, 'utf8');
}

function scanAndLogTranscriptErrors(sessionKey) {
  if (!sessionKey) {
    return { scanned: 0, logged: 0 };
  }

  const workspaceDir = resolveWorkspaceDir(sessionKey);
  const sessionFile = resolveSessionFile(sessionKey);
  if (!sessionFile) {
    debugLog('No session file found for transcript scan', { sessionKey });
    return { scanned: 0, logged: 0 };
  }

  const { errorsFile, stateFile } = ensureLearningsFiles(workspaceDir);
  const state = loadState(stateFile);
  const processed = new Set(state.processedSignatures);
  const transcriptErrors = extractTranscriptErrors(sessionKey, sessionFile);

  let logged = 0;
  for (const item of transcriptErrors) {
    if (processed.has(item.signature)) {
      continue;
    }
    appendErrorEntry(errorsFile, item);
    processed.add(item.signature);
    logged += 1;
  }

  state.processedSignatures = Array.from(processed).slice(-MAX_PROCESSED_SIGNATURES);
  saveState(stateFile, state);
  debugLog('Transcript scan complete', {
    sessionKey,
    sessionFile,
    scanned: transcriptErrors.length,
    logged,
  });

  return { scanned: transcriptErrors.length, logged };
}

const handler = async (event) => {
  if (!event || typeof event !== 'object') {
    return;
  }

  if (event.type === 'agent' && event.action === 'bootstrap') {
    if (!event.context || typeof event.context !== 'object') {
      return;
    }

    const sessionKey = event.sessionKey || '';
    if (sessionKey.includes(':subagent:')) {
      return;
    }

    if (Array.isArray(event.context.bootstrapFiles)) {
      const alreadyInjected = event.context.bootstrapFiles.some((file) => {
        return file && typeof file === 'object' && file.path === 'SELF_IMPROVEMENT_REMINDER.md';
      });
      if (!alreadyInjected) {
        event.context.bootstrapFiles.push({
          path: 'SELF_IMPROVEMENT_REMINDER.md',
          content: REMINDER_CONTENT,
          virtual: true,
        });
      }
    }

    scanAndLogTranscriptErrors(sessionKey);
    return;
  }

  if (event.type === 'message' && event.action === 'preprocessed') {
    scanAndLogTranscriptErrors(event.sessionKey || '');
  }
};

module.exports = handler;
module.exports.default = handler;
```

### Context
- Tool: read
- Parameters: {
  "file_path": "/Users/whope/.openclaw/workspace/skills/self-improving-agent/hooks/openclaw/handler.js"
}
- Session: agent:main:main
- Tool Call ID: function.read:8

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: f7e1d884ce455c0a
- Recurrence-Count: 1
- First-Seen: 2026-03-14
- Last-Seen: 2026-03-14

---

## [ERR-20260314-EHP] read

**Logged**: 2026-03-14T22:22:04.680+08:00
**Priority**: high
**Status**: pending
**Area**: config

### Summary
Tool execution failed: read

### Error
```
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

import type { HookHandler } from 'openclaw/hooks';

const REMINDER_CONTENT = `
## Self-Improvement Reminder

After completing tasks, evaluate if any learnings should be captured:

**Log when:**
- User corrects you → \`.learnings/LEARNINGS.md\`
- Command/operation fails → \`.learnings/ERRORS.md\`
- User wants missing capability → \`.learnings/FEATURE_REQUESTS.md\`
- You discover your knowledge was wrong → \`.learnings/LEARNINGS.md\`
- You find a better approach → \`.learnings/LEARNINGS.md\`

**Promote when pattern is proven:**
- Behavioral patterns → \`SOUL.md\`
- Workflow improvements → \`AGENTS.md\`
- Tool gotchas → \`TOOLS.md\`

Keep entries simple: date, title, what happened, what to do differently.
`.trim();

const MAX_TRANSCRIPT_BYTES = 5 * 1024 * 1024;
const MAX_PROCESSED_SIGNATURES = 500;

type SessionStoreEntry = {
  sessionId?: string;
  sessionFile?: string;
  workspace?: string;
};

type TranscriptError = {
  signature: string;
  sessionKey: string;
  toolName: string;
  toolCallId: string | null;
  params: unknown;
  errorMessage: string;
  timestamp: string;
};

type HookState = {
  processedSignatures: string[];
};

function debugLog(message: string, data?: unknown): void {
  try {
    const debugFile = path.join(process.env.HOME || '/tmp', '.openclaw-hook-debug.log');
    const timestamp = new Date().toISOString();
    const logEntry = `[${timestamp}] ${message}\n${data ? JSON.stringify(data, null, 2) : ''}\n\n`;
    fs.appendFileSync(debugFile, logEntry, 'utf8');
  } catch {
    // Ignore debug failures.
  }
}

function safeReadJson(filePath: string): unknown {
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch {
    return null;
  }
}

function resolveStateDir(): string {
  return process.env.OPENCLAW_STATE_DIR || path.join(process.env.HOME || '/tmp', '.openclaw');
}

function parseAgentIdFromSessionKey(sessionKey: string): string {
  const match = /^agent:([^:]+):/.exec(sessionKey || '');
  return match ? match[1] : 'main';
}

function resolveWorkspaceDir(sessionKey: string): string {
  const stateDir = resolveStateDir();
  const configPath = path.join(stateDir, 'openclaw.json');
  const cfg = safeReadJson(configPath) as
    | {
        agents?: {
          defaults?: { workspace?: string };
          list?: Array<{ id?: string; workspace?: string }>;
        };
      }
    | null;

  const agentId = parseAgentIdFromSessionKey(sessionKey);
  const agentEntry = Array.isArray(cfg?.agents?.list)
    ? cfg?.agents?.list.find((entry) => entry?.id === agentId)
    : undefined;

  if (typeof agentEntry?.workspace === 'string' && agentEntry.workspace.trim()) {
    return agentEntry.workspace.trim();
  }
  if (typeof cfg?.agents?.defaults?.workspace === 'string' && cfg.agents.defaults.workspace.trim()) {
    return cfg.agents.defaults.workspace.trim();
  }
  return path.join(stateDir, 'workspace');
}

function resolveSessionFile(sessionKey: string): string | null {
  const stateDir = resolveStateDir();
  const agentId = parseAgentIdFromSessionKey(sessionKey);
  const sessionsDir = path.join(stateDir, 'agents', agentId, 'sessions');
  const storePath = path.join(sessionsDir, 'sessions.json');
  const store = safeReadJson(storePath) as Record<string, SessionStoreEntry> | null;
  if (!store || typeof store !== 'object') {
    return null;
  }

  const entry = store[sessionKey];
  if (!entry || typeof entry !== 'object') {
    return null;
  }

  if (typeof entry.sessionFile === 'string' && fs.existsSync(entry.sessionFile)) {
    return entry.sessionFile;
  }
  if (typeof entry.sessionId === 'string') {
    const candidate = path.join(sessionsDir, `${entry.sessionId}.jsonl`);
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return null;
}

function inferArea(toolName: string): string {
  if (toolName.includes('git') || toolName.includes('github')) return 'infra';
  if (toolName.includes('file') || toolName.includes('read') || toolName.includes('write')) return 'config';
  if (toolName.includes('exec') || toolName.includes('shell')) return 'infra';
  if (toolName.includes('web') || toolName.includes('http')) return 'backend';
  return 'unknown';
}

function generateErrorId(): string {
  const date = new Date().toISOString().slice(0, 10).replace(/-/g, '');
  const random = Math.random().toString(36).substring(2, 5).toUpperCase();
  return `ERR-${date}-${random}`;
}

function extractTextContent(content: unknown): string {
  if (!Array.isArray(content)) {
    return '';
  }
  return content
    .filter((item) => item && typeof item === 'object' && (item as { type?: string }).type === 'text')
    .map((item) => ((item as { text?: string }).text ?? ''))
    .join('\n');
}

function parseToolErrorMessage(message: {
  content?: unknown;
  details?: { error?: string; status?: string; aggregated?: string };
}): string | null {
  const text = extractTextContent(message.content);
  const trimmed = text.trim();

  const fromDetails =
    (typeof message.details?.error === 'string' && message.details.error) ||
    (message.details?.status === 'error' && typeof message.details?.aggregated === 'string'
      ? message.details.aggregated
      : null);
  if (fromDetails) {
    return fromDetails.trim();
  }

  if (!trimmed) {
    return null;
  }

  try {
    const parsed = JSON.parse(trimmed) as { error?: string; message?: string } | null;
    if (parsed && typeof parsed === 'object') {
      if (typeof parsed.error === 'string' && parsed.error.trim()) {
        return parsed.error.trim();
      }
      if (typeof parsed.message === 'string' && parsed.message.trim()) {
        return parsed.message.trim();
      }
    }
  } catch {
    // Ignore JSON parse failure.
  }

  return trimmed;
}

function isToolErrorMessage(message: {
  role?: string;
  isError?: boolean;
  content?: unknown;
  details?: { status?: string };
}): boolean {
  if (message.role !== 'toolResult') {
    return false;
  }

  if (message.details?.status === 'error') {
    return true;
  }

  const text = extractTextContent(message.content);
  if (!text) {
    return false;
  }

  if (message.isError === true) {
    return true;
  }

  if (text.includes('Validation failed for tool')) {
    return true;
  }

  try {
    const parsed = JSON.parse(text) as { status?: string } | null;
    return Boolean(parsed && typeof parsed === 'object' && parsed.status === 'error');
  } catch {
    return text.includes('ENOENT') || text.includes('Error:') || text.startsWith('Validation failed for tool');
  }
}

function buildToolCallMap(entries: Array<{ type?: string; message?: any }>): Map<string, { toolName: string; params: unknown }> {
  const map = new Map<string, { toolName: string; params: unknown }>();
  for (const entry of entries) {
    if (entry?.type !== 'message' || entry?.message?.role !== 'assistant') {
      continue;
    }
    const content = Array.isArray(entry.message.content) ? entry.message.content : [];
    for (const block of content) {
      if (!block || typeof block !== 'object') continue;
      if (block.type !== 'toolCall' || typeof block.id !== 'string') continue;
      map.set(block.id, {
        toolName: typeof block.name === 'string' ? block.name : 'unknown',
        params: block.arguments ?? {},
      });
    }
  }
  return map;
}

function extractTranscriptErrors(sessionKey: string, sessionFile: string): TranscriptError[] {
  const stats = fs.statSync(sessionFile);
  if (stats.size > MAX_TRANSCRIPT_BYTES) {
    debugLog('Skipping transcript scan: file too large', { sessionKey, sessionFile, size: stats.size });
    return [];
  }

  const entries = fs
    .readFileSync(sessionFile, 'utf8')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      try {
        return JSON.parse(line);
      } catch {
        return null;
      }
    })
    .filter(Boolean) as Array<{ type?: string; timestamp?: string; message?: any }>;

  const toolCalls = buildToolCallMap(entries);
  const errors: TranscriptError[] = [];

  for (const entry of entries) {
    if (entry.type !== 'message' || !isToolErrorMessage(entry.message ?? {})) {
      continue;
    }

    const message = entry.message;
    const toolCall = toolCalls.get(message.toolCallId);
    const toolName = message.toolName || toolCall?.toolName || 'unknown';
    const params = toolCall?.params || {};
    const errorMessage = parseToolErrorMessage(message);
    if (!errorMessage) {
      continue;
    }

    const signature = crypto
      .createHash('sha256')
      .update([sessionKey, message.toolCallId || '', toolName, errorMessage].join('|'))
      .digest('hex')
      .slice(0, 16);

    errors.push({
      signature,
      sessionKey,
      toolName,
      toolCallId: message.toolCallId || null,
      params,
      errorMessage,
      timestamp: message.timestamp || entry.timestamp || new Date().toISOString(),
    });
  }

  return errors;
}

function ensureLearningsFiles(workspaceDir: string): { errorsFile: string; stateFile: string } {
  const learningsDir = path.join(workspaceDir, '.learnings');
  const errorsFile = path.join(learningsDir, 'ERRORS.md');
  const stateFile = path.join(learningsDir, '.self-improvement-state.json');
  if (!fs.existsSync(learningsDir)) {
    fs.mkdirSync(learningsDir, { recursive: true });
  }
  if (!fs.existsSync(errorsFile)) {
    fs.writeFileSync(errorsFile, '# ERRORS.md - 错误记录\n\n记录命令失败和异常。\n\n## 错误记录\n\n', 'utf8');
  }
  return { errorsFile, stateFile };
}

function loadState(stateFile: string): HookState {
  const parsed = safeReadJson(stateFile) as HookState | null;
  if (parsed && Array.isArray(parsed.processedSignatures)) {
    return parsed;
  }
  return { processedSignatures: [] };
}

function saveState(stateFile: string, state: HookState): void {
  fs.writeFileSync(stateFile, JSON.stringify(state, null, 2), 'utf8');
}

function appendErrorEntry(errorsFile: string, item: TranscriptError): void {
  const entry = `
## [${generateErrorId()}] ${item.toolName}

**Logged**: ${new Date(item.timestamp).toISOString()}
**Priority**: high
**Status**: pending
**Area**: ${inferArea(item.toolName)}

### Summary
Tool execution failed: ${item.toolName}

### Error
\`\`\`
${item.errorMessage}
\`\`\`

### Context
- Tool: ${item.toolName}
- Parameters: ${JSON.stringify(item.params, null, 2)}
- Session: ${item.sessionKey}
- Tool Call ID: ${item.toolCallId || 'unknown'}

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: ${item.signature}

---
`;
  fs.appendFileSync(errorsFile, entry, 'utf8');
}

function scanAndLogTranscriptErrors(sessionKey: string): { scanned: number; logged: number } {
  if (!sessionKey) {
    return { scanned: 0, logged: 0 };
  }

  const workspaceDir = resolveWorkspaceDir(sessionKey);
  const sessionFile = resolveSessionFile(sessionKey);
  if (!sessionFile) {
    debugLog('No session file found for transcript scan', { sessionKey });
    return { scanned: 0, logged: 0 };
  }

  const { errorsFile, stateFile } = ensureLearningsFiles(workspaceDir);
  const state = loadState(stateFile);
  const processed = new Set(state.processedSignatures);
  const transcriptErrors = extractTranscriptErrors(sessionKey, sessionFile);

  let logged = 0;
  for (const item of transcriptErrors) {
    if (processed.has(item.signature)) {
      continue;
    }
    appendErrorEntry(errorsFile, item);
    processed.add(item.signature);
    logged += 1;
  }

  state.processedSignatures = Array.from(processed).slice(-MAX_PROCESSED_SIGNATURES);
  saveState(stateFile, state);
  debugLog('Transcript scan complete', {
    sessionKey,
    sessionFile,
    scanned: transcriptErrors.length,
    logged,
  });

  return { scanned: transcriptErrors.length, logged };
}

const handler: HookHandler = async (event) => {
  if (!event || typeof event !== 'object') {
    return;
  }

  if (event.type === 'agent' && event.action === 'bootstrap') {
    if (!event.context || typeof event.context !== 'object') {
      return;
    }

    const sessionKey = event.sessionKey || '';
    if (sessionKey.includes(':subagent:')) {
      return;
    }

    if (Array.isArray(event.context.bootstrapFiles)) {
      const alreadyInjected = event.context.bootstrapFiles.some((file) => {
        return file && typeof file === 'object' && file.path === 'SELF_IMPROVEMENT_REMINDER.md';
      });
      if (!alreadyInjected) {
        event.context.bootstrapFiles.push({
          path: 'SELF_IMPROVEMENT_REMINDER.md',
          content: REMINDER_CONTENT,
          virtual: true,
        });
      }
    }

    scanAndLogTranscriptErrors(sessionKey);
    return;
  }

  if (event.type === 'message' && event.action === 'preprocessed') {
    scanAndLogTranscriptErrors(event.sessionKey || '');
  }
};

export default handler;
```

### Context
- Tool: read
- Parameters: {
  "file_path": "/Users/whope/.openclaw/workspace/skills/self-improving-agent/hooks/openclaw/handler.ts"
}
- Session: agent:main:main
- Tool Call ID: function.read:9

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: 0c19f6068e1166e4
- Recurrence-Count: 1
- First-Seen: 2026-03-14
- Last-Seen: 2026-03-14

---

## [ERR-20260314-93Z] exec

**Logged**: 2026-03-14T22:32:06.564+08:00
**Priority**: high
**Status**: pending
**Area**: infra

### Summary
Tool execution failed: exec

### Error
```
exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow).
```

### Context
- Tool: exec
- Parameters: {
  "command": "ls -la ~/.openclaw/hooks/ 2>/dev/null || echo \"hooks目录不存在\"",
  "host": "gateway"
}
- Session: agent:main:main
- Tool Call ID: function.exec:1

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: 2731781bcff1b15a
- Recurrence-Count: 4
- First-Seen: 2026-03-14
- Last-Seen: 2026-03-14

---

## [ERR-20260314-9L1] read

**Logged**: 2026-03-14T23:00:19.181+08:00
**Priority**: high
**Status**: pending
**Area**: config

### Summary
Tool execution failed: read

### Error
```
{"type":"session","version":3,"id":"baa90d28-2cce-4268-b8b2-e171dc349e81","timestamp":"2026-03-14T14:29:35.869Z","cwd":"/Users/whope/.openclaw/workspace"}
{"type":"model_change","id":"9c3e3221","parentId":null,"timestamp":"2026-03-14T14:29:35.870Z","provider":"bailian","modelId":"kimi-k2.5"}
{"type":"thinking_level_change","id":"d0da31a6","parentId":"9c3e3221","timestamp":"2026-03-14T14:29:35.870Z","thinkingLevel":"off"}
{"type":"custom","customType":"model-snapshot","data":{"timestamp":1773498575871,"provider":"bailian","modelApi":"openai-completions","modelId":"kimi-k2.5"},"id":"75b72cac","parentId":"d0da31a6","timestamp":"2026-03-14T14:29:35.871Z"}
{"type":"message","id":"7ac27536","parentId":"75b72cac","timestamp":"2026-03-14T14:29:35.876Z","message":{"role":"user","content":[{"type":"text","text":"Sender (untrusted metadata):\n```json\n{\n  \"label\": \"openclaw-tui (gateway-client)\",\n  \"id\": \"gateway-client\",\n  \"name\": \"openclaw-tui\",\n  \"username\": \"openclaw-tui\"\n}\n```\n\n[Sat 2026-03-14 22:29 GMT+8] 你的自我进化技能的hook里有什么机制"}],"timestamp":1773498575873}}
{"type":"message","id":"6283a2a7","parentId":"7ac27536","timestamp":"2026-03-14T14:29:37.688Z","message":{"role":"assistant","content":[{"type":"toolCall","id":"functions.read:0","name":"read","arguments":{"file_path":"/Users/whope/.openclaw/workspace/skills/self-improving-agent/SKILL.md"}}],"api":"openai-completions","provider":"bailian","model":"kimi-k2.5","usage":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"totalTokens":0,"cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"total":0}},"stopReason":"toolUse","timestamp":1773498575875}}
{"type":"message","id":"6b22e736","parentId":"6283a2a7","timestamp":"2026-03-14T14:29:37.707Z","message":{"role":"toolResult","toolCallId":"functions.read:0","toolName":"read","content":[{"type":"text","text":"---\nname: self-improvement\ndescription: \"Log errors, corrections, missing capabilities, and recurring better patterns to markdown so future sessions improve.\"\nmetadata:\n---\n\n# Self-Improvement Skill\n\nLog learnings and errors to markdown files for continuous improvement. Coding agents can later process these into fixes, and important learnings get promoted to project memory.\n\n## Quick Reference\n\n| Situation | Action |\n|-----------|--------|\n| Command/operation fails | Log to `.learnings/ERRORS.md` |\n| User corrects you | Log to `.learnings/LEARNINGS.md` with category `correction` |\n| User wants missing feature | Log to `.learnings/FEATURE_REQUESTS.md` |\n| API/external tool fails | Log to `.learnings/ERRORS.md` with integration details |\n| Knowledge was outdated | Log to `.learnings/LEARNINGS.md` with category `knowledge_gap` |\n| Found better approach | Log to `.learnings/LEARNINGS.md` with category `best_practice` |\n| Simplify/Harden recurring patterns | Log/update `.learnings/LEARNINGS.md` with `Source: simplify-and-harden` and a stable `Pattern-Key` |\n| Similar to existing entry | Link with `**See Also**`, consider priority bump |\n| Broadly applicable learning | Promote to `CLAUDE.md`, `AGENTS.md`, and/or `.github/copilot-instructions.md` |\n| Workflow improvements | Promote to `AGENTS.md` (OpenClaw workspace) |\n| Tool gotchas | Promote to `TOOLS.md` (OpenClaw workspace) |\n| Behavioral patterns | Promote to `SOUL.md` (OpenClaw workspace) |\n\n## OpenClaw Setup (Recommended)\n\nOpenClaw is the primary platform for this skill. It uses workspace-based prompt injection with automatic skill loading.\n\n### Installation\n\n**Via ClawdHub (recommended):**\n```bash\nclawdhub install self-improving-agent\n```\n\n**Manual:**\n```bash\ngit clone https://github.com/peterskoett/self-improving-agent.git ~/.openclaw/skills/self-improving-agent\n```\n\nRemade for openclaw from original repo : https://github.com/pskoett/pskoett-ai-skills - https://github.com/pskoett/pskoett-ai-skills/tree/main/skills/self-improvement\n\n### Workspace Structure\n\nOpenClaw injects these files into every session:\n\n```\n~/.openclaw/workspace/\n├── AGENTS.md          # Multi-agent workflows, delegation patterns\n├── SOUL.md            # Behavioral guidelines, personality, principles\n├── TOOLS.md           # Tool capabilities, integration gotchas\n├── MEMORY.md          # Long-term memory (main session only)\n├── memory/            # Daily memory files\n│   └── YYYY-MM-DD.md\n└── .learnings/        # This skill's log files\n    ├── LEARNINGS.md\n    ├── ERRORS.md\n    └── FEATURE_REQUESTS.md\n```\n\n### Create Learning Files\n\n```bash\nmkdir -p ~/.openclaw/workspace/.learnings\n```\n\nThen create the log files (or copy from `assets/`):\n- `LEARNINGS.md` — corrections, knowledge gaps, best practices\n- `ERRORS.md` — command failures, exceptions\n- `FEATURE_REQUESTS.md` — user-requested capabilities\n\n### Promotion Targets\n\nWhen learnings prove broadly applicable, promote them to workspace files:\n\n| Learning Type | Promote To | Example |\n|---------------|------------|---------|\n| Behavioral patterns | `SOUL.md` | \"Be concise, avoid disclaimers\" |\n| Workflow improvements | `AGENTS.md` | \"Spawn sub-agents for long tasks\" |\n| Tool gotchas | `TOOLS.md` | \"Git push needs auth configured first\" |\n\n### Inter-Session Communication\n\nOpenClaw provides tools to share learnings across sessions:\n\n- **sessions_list** — View active/recent sessions\n- **sessions_history** — Read another session's transcript  \n- **sessions_send** — Send a learning to another session\n- **sessions_spawn** — Spawn a sub-agent for background work\n\n### Optional: Enable Hook\n\nFor automatic reminders at session start:\n\n```bash\n# Copy hook to OpenClaw hooks directory\ncp -r hooks/openclaw ~/.openclaw/hooks/self-improvement\n\n# Enable it\nopenclaw hooks enable self-improvement\n```\n\nSee `references/openclaw-integration.md` for complete details.\n\n---\n\n## Generic Setup (Other Agents)\n\nFor Claude Code, Codex, Copilot, or other agents, create `.learnings/` in your project:\n\n```bash\nmkdir -p .learnings\n```\n\nCopy templates from `assets/` or create files with headers.\n\n### Add reference to agent files AGENTS.md, CLAUDE.md, or .github/copilot-instructions.md to remind yourself to log learnings. (this is an alternative to hook-based reminders)\n\n#### Self-Improvement Workflow\n\nWhen errors or corrections occur:\n1. Log to `.learnings/ERRORS.md`, `LEARNINGS.md`, or `FEATURE_REQUESTS.md`\n2. Review and promote broadly applicable learnings to:\n   - `CLAUDE.md` - project facts and conventions\n   - `AGENTS.md` - workflows and automation\n   - `.github/copilot-instructions.md` - Copilot context\n\n## Logging Format\n\n### Learning Entry\n\nAppend to `.learnings/LEARNINGS.md`:\n\n```markdown\n## [LRN-YYYYMMDD-XXX] category\n\n**Logged**: ISO-8601 timestamp\n**Priority**: low | medium | high | critical\n**Status**: pending\n**Area**: frontend | backend | infra | tests | docs | config\n\n### Summary\nOne-line description of what was learned\n\n### Details\nFull context: what happened, what was wrong, what's correct\n\n### Suggested Action\nSpecific fix or improvement to make\n\n### Metadata\n- Source: conversation | error | user_feedback\n- Related Files: path/to/file.ext\n- Tags: tag1, tag2\n- See Also: LRN-20250110-001 (if related to existing entry)\n- Pattern-Key: simplify.dead_code | harden.input_validation (optional, for recurring-pattern tracking)\n- Recurrence-Count: 1 (optional)\n- First-Seen: 2025-01-15 (optional)\n- Last-Seen: 2025-01-15 (optional)\n\n---\n```\n\n### Error Entry\n\nAppend to `.learnings/ERRORS.md`:\n\n```markdown\n## [ERR-YYYYMMDD-XXX] skill_or_command_name\n\n**Logged**: ISO-8601 timestamp\n**Priority**: high\n**Status**: pending\n**Area**: frontend | backend | infra | tests | docs | config\n\n### Summary\nBrief description of what failed\n\n### Error\n```\nActual error message or output\n```\n\n### Context\n- Command/operation attempted\n- Input or parameters used\n- Environment details if relevant\n\n### Suggested Fix\nIf identifiable, what might resolve this\n\n### Metadata\n- Reproducible: yes | no | unknown\n- Related Files: path/to/file.ext\n- See Also: ERR-20250110-001 (if recurring)\n\n---\n```\n\n### Feature Request Entry\n\nAppend to `.learnings/FEATURE_REQUESTS.md`:\n\n```markdown\n## [FEAT-YYYYMMDD-XXX] capability_name\n\n**Logged**: ISO-8601 timestamp\n**Priority**: medium\n**Status**: pending\n**Area**: frontend | backend | infra | tests | docs | config\n\n### Requested Capability\nWhat the user wanted to do\n\n### User Context\nWhy they needed it, what problem they're solving\n\n### Complexity Estimate\nsimple | medium | complex\n\n### Suggested Implementation\nHow this could be built, what it might extend\n\n### Metadata\n- Frequency: first_time | recurring\n- Related Features: existing_feature_name\n\n---\n```\n\n## ID Generation\n\nFormat: `TYPE-YYYYMMDD-XXX`\n- TYPE: `LRN` (learning), `ERR` (error), `FEAT` (feature)\n- YYYYMMDD: Current date\n- XXX: Sequential number or random 3 chars (e.g., `001`, `A7B`)\n\nExamples: `LRN-20250115-001`, `ERR-20250115-A3F`, `FEAT-20250115-002`\n\n## Resolving Entries\n\nWhen an issue is fixed, update the entry:\n\n1. Change `**Status**: pending` → `**Status**: resolved`\n2. Add resolution block after Metadata:\n\n```markdown\n### Resolution\n- **Resolved**: 2025-01-16T09:00:00Z\n- **Commit/PR**: abc123 or #42\n- **Notes**: Brief description of what was done\n```\n\nOther status values:\n- `in_progress` - Actively being worked on\n- `wont_fix` - Decided not to address (add reason in Resolution notes)\n- `promoted` - Elevated to CLAUDE.md, AGENTS.md, or .github/copilot-instructions.md\n\n## Promoting to Project Memory\n\nWhen a learning is broadly applicable (not a one-off fix), promote it to permanent project memory.\n\n### When to Promote\n\n- Learning applies across multiple files/features\n- Knowledge any contributor (human or AI) should know\n- Prevents recurring mistakes\n- Documents project-specific conventions\n\n### Promotion Targets\n\n| Target | What Belongs There |\n|--------|-------------------|\n| `CLAUDE.md` | Project facts, conventions, gotchas for all Claude interactions |\n| `AGENTS.md` | Agent-specific workflows, tool usage patterns, automation rules |\n| `.github/copilot-instructions.md` | Project context and conventions for GitHub Copilot |\n| `SOUL.md` | Behavioral guidelines, communication style, principles (OpenClaw workspace) |\n| `TOOLS.md` | Tool capabilities, usage patterns, integration gotchas (OpenClaw workspace) |\n\n### How to Promote\n\n1. **Distill** the learning into a concise rule or fact\n2. **Add** to appropriate section in target file (create file if needed)\n3. **Update** original entry:\n   - Change `**Status**: pending` → `**Status**: promoted`\n   - Add `**Promoted**: CLAUDE.md`, `AGENTS.md`, or `.github/copilot-instructions.md`\n\n### Promotion Examples\n\n**Learning** (verbose):\n> Project uses pnpm workspaces. Attempted `npm install` but failed. \n> Lock file is `pnpm-lock.yaml`. Must use `pnpm install`.\n\n**In CLAUDE.md** (concise):\n```markdown\n## Build & Dependencies\n- Package manager: pnpm (not npm) - use `pnpm install`\n```\n\n**Learning** (verbose):\n> When modifying API endpoints, must regenerate TypeScript client.\n> Forgetting this causes type mismatches at runtime.\n\n**In AGENTS.md** (actionable):\n```markdown\n## After API Changes\n1. Regenerate client: `pnpm run generate:api`\n2. Check for type errors: `pnpm tsc --noEmit`\n```\n\n## Recurring Pattern Detection\n\nIf logging something similar to an existing entry:\n\n1. **Search first**: `grep -r \"keyword\" .learnings/`\n2. **Link entries**: Add `**See Also**: ERR-20250110-001` in Metadata\n3. **Bump priority** if issue keeps recurring\n4. **Consider systemic fix**: Recurring issues often indicate:\n   - Missing documentation (→ promote to CLAUDE.md or .github/copilot-instructions.md)\n   - Missing automation (→ add to AGENTS.md)\n   - Architectural problem (→ create tech debt ticket)\n\n## Simplify & Harden Feed\n\nUse this workflow to ingest recurring patterns from the `simplify-and-harden`\nskill and turn them into durable prompt guidance.\n\n### Ingestion Workflow\n\n1. Read `simplify_and_harden.learning_loop.candidates` from the task summary.\n2. For each candidate, use `pattern_key` as the stable dedupe key.\n3. Search `.learnings/LEARNINGS.md` for an existing entry with that key:\n   - `grep -n \"Pattern-Key: <pattern_key>\" .learnings/LEARNINGS.md`\n4. If found:\n   - Increment `Recurrence-Count`\n   - Update `Last-Seen`\n   - Add `See Also` links to related entries/tasks\n5. If not found:\n   - Create a new `LRN-...` entry\n   - Set `Source: simplify-and-harden`\n   - Set `Pattern-Key`, `Recurrence-Count: 1`, and `First-Seen`/`Last-Seen`\n\n### Promotion Rule (System Prompt Feedback)\n\nPromote recurring patterns into agent context/system prompt files when all are true:\n\n- `Recurrence-Count >= 3`\n- Seen across at least 2 distinct tasks\n- Occurred within a 30-day window\n\nPromotion targets:\n- `CLAUDE.md`\n- `AGENTS.md`\n- `.github/copilot-instructions.md`\n- `SOUL.md` / `TOOLS.md` for OpenClaw workspace-level guidance when applicable\n\nWrite promoted rules as short prevention rules (what to do before/while coding),\nnot long incident write-ups.\n\n## Periodic Review\n\nReview `.learnings/` at natural breakpoints:\n\n### When to Review\n- Before starting a new major task\n- After completing a feature\n- When working in an area with past learnings\n- Weekly during active development\n\n### Quick Status Check\n```bash\n# Count pending items\ngrep -h \"Status\\*\\*: pending\" .learnings/*.md | wc -l\n\n# List pending high-priority items\ngrep -B5 \"Priority\\*\\*: high\" .learnings/*.md | grep \"^## \\[\"\n\n# Find learnings for a specific area\ngrep -l \"Area\\*\\*: backend\" .learnings/*.md\n```\n\n### Review Actions\n- Resolve fixed items\n- Promote applicable learnings\n- Link related entries\n- Escalate recurring issues\n\n## Detection Triggers\n\nAutomatically log when you notice:\n\n**Corrections** (→ learning with `correction` category):\n- \"No, that's not right...\"\n- \"Actually, it should be...\"\n- \"You're wrong about...\"\n- \"That's outdated...\"\n\n**Feature Requests** (→ feature request):\n- \"Can you also...\"\n- \"I wish you could...\"\n- \"Is there a way to...\"\n- \"Why can't you...\"\n\n**Knowledge Gaps** (→ learning with `knowledge_gap` category):\n- User provides information you didn't know\n- Documentation you referenced is outdated\n- API behavior differs from your understanding\n\n**Errors** (→ error entry):\n- Command returns non-zero exit code\n- Exception or stack trace\n- Unexpected output or behavior\n- Timeout or connection failure\n\n## Priority Guidelines\n\n| Priority | When to Use |\n|----------|-------------|\n| `critical` | Blocks core functionality, data loss risk, security issue |\n| `high` | Significant impact, affects common workflows, recurring issue |\n| `medium` | Moderate impact, workaround exists |\n| `low` | Minor inconvenience, edge case, nice-to-have |\n\n## Area Tags\n\nUse to filter learnings by codebase region:\n\n| Area | Scope |\n|------|-------|\n| `frontend` | UI, components, client-side code |\n| `backend` | API, services, server-side code |\n| `infra` | CI/CD, deployment, Docker, cloud |\n| `tests` | Test files, testing utilities, coverage |\n| `docs` | Documentation, comments, READMEs |\n| `config` | Configuration files, environment, settings |\n\n## Best Practices\n\n1. **Log immediately** - context is freshest right after the issue\n2. **Be specific** - future agents need to understand quickly\n3. **Include reproduction steps** - especially for errors\n4. **Link related files** - makes fixes easier\n5. **Suggest concrete fixes** - not just \"investigate\"\n6. **Use consistent categories** - enables filtering\n7. **Promote aggressively** - if in doubt, add to CLAUDE.md or .github/copilot-instructions.md\n8. **Review regularly** - stale learnings lose value\n\n## Gitignore Options\n\n**Keep learnings local** (per-developer):\n```gitignore\n.learnings/\n```\n\n**Track learnings in repo** (team-wide):\nDon't add to .gitignore - learnings become shared knowledge.\n\n**Hybrid** (track templates, ignore entries):\n```gitignore\n.learnings/*.md\n!.learnings/.gitkeep\n```\n\n## Hook Integration\n\nEnable automatic reminders through agent hooks. This is **opt-in** - you must explicitly configure hooks.\n\n### Quick Setup (Claude Code / Codex)\n\nCreate `.claude/settings.json` in your project:\n\n```json\n{\n  \"hooks\": {\n    \"UserPromptSubmit\": [{\n      \"matcher\": \"\",\n      \"hooks\": [{\n        \"type\": \"command\",\n        \"command\": \"./skills/self-improvement/scripts/activator.sh\"\n      }]\n    }]\n  }\n}\n```\n\nThis injects a learning evaluation reminder after each prompt (~50-100 tokens overhead).\n\n### Full Setup (With Error Detection)\n\n```json\n{\n  \"hooks\": {\n    \"UserPromptSubmit\": [{\n      \"matcher\": \"\",\n      \"hooks\": [{\n        \"type\": \"command\",\n        \"command\": \"./skills/self-improvement/scripts/activator.sh\"\n      }]\n    }],\n    \"PostToolUse\": [{\n      \"matcher\": \"Bash\",\n      \"hooks\": [{\n        \"type\": \"command\",\n        \"command\": \"./skills/self-improvement/scripts/error-detector.sh\"\n      }]\n    }]\n  }\n}\n```\n\n### Available Hook Scripts\n\n| Script | Hook Type | Purpose |\n|--------|-----------|---------|\n| `scripts/activator.sh` | UserPromptSubmit | Reminds to evaluate learnings after tasks |\n| `scripts/error-detector.sh` | PostToolUse (Bash) | Triggers on command errors |\n\nSee `references/hooks-setup.md` for detailed configuration and troubleshooting.\n\n## Automatic Skill Extraction\n\nWhen a learning is valuable enough to become a reusable skill, extract it using the provided helper.\n\n### Skill Extraction Criteria\n\nA learning qualifies for skill extraction when ANY of these apply:\n\n| Criterion | Description |\n|-----------|-------------|\n| **Recurring** | Has `See Also` links to 2+ similar issues |\n| **Verified** | Status is `resolved` with working fix |\n| **Non-obvious** | Required actual debugging/investigation to discover |\n| **Broadly applicable** | Not project-specific; useful across codebases |\n| **User-flagged** | User says \"save this as a skill\" or similar |\n\n### Extraction Workflow\n\n1. **Identify candidate**: Learning meets extraction criteria\n2. **Run helper** (or create manually):\n   ```bash\n   ./skills/self-improvement/scripts/extract-skill.sh skill-name --dry-run\n   ./skills/self-improvement/scripts/extract-skill.sh skill-name\n   ```\n3. **Customize SKILL.md**: Fill in template with learning content\n4. **Update learning**: Set status to `promoted_to_skill`, add `Skill-Path`\n5. **Verify**: Read skill in fresh session to ensure it's self-contained\n\n### Manual Extraction\n\nIf you prefer manual creation:\n\n1. Create `skills/<skill-name>/SKILL.md`\n2. Use template from `assets/SKILL-TEMPLATE.md`\n3. Follow [Agent Skills spec](https://agentskills.io/specification):\n   - YAML frontmatter with `name` and `description`\n   - Name must match folder name\n   - No README.md inside skill folder\n\n### Extraction Detection Triggers\n\nWatch for these signals that a learning should become a skill:\n\n**In conversation:**\n- \"Save this as a skill\"\n- \"I keep running into this\"\n- \"This would be useful for other projects\"\n- \"Remember this pattern\"\n\n**In learning entries:**\n- Multiple `See Also` links (recurring issue)\n- High priority + resolved status\n- Category: `best_practice` with broad applicability\n- User feedback praising the solution\n\n### Skill Quality Gates\n\nBefore extraction, verify:\n\n- [ ] Solution is tested and working\n- [ ] Description is clear without original context\n- [ ] Code examples are self-contained\n- [ ] No project-specific hardcoded values\n- [ ] Follows skill naming conventions (lowercase, hyphens)\n\n## Multi-Agent Support\n\nThis skill works across different AI coding agents with agent-specific activation.\n\n### Claude Code\n\n**Activation**: Hooks (UserPromptSubmit, PostToolUse)\n**Setup**: `.claude/settings.json` with hook configuration\n**Detection**: Automatic via hook scripts\n\n### Codex CLI\n\n**Activation**: Hooks (same pattern as Claude Code)\n**Setup**: `.codex/settings.json` with hook configuration\n**Detection**: Automatic via hook scripts\n\n### GitHub Copilot\n\n**Activation**: Manual (no hook support)\n**Setup**: Add to `.github/copilot-instructions.md`:\n\n```markdown\n## Self-Improvement\n\nAfter solving non-obvious issues, consider logging to `.learnings/`:\n1. Use format from self-improvement skill\n2. Link related entries with See Also\n3. Promote high-value learnings to skills\n\nAsk in chat: \"Should I log this as a learning?\"\n```\n\n**Detection**: Manual review at session end\n\n### OpenClaw\n\n**Activation**: Workspace injection + inter-agent messaging\n**Setup**: See \"OpenClaw Setup\" section above\n**Detection**: Via session tools and workspace files\n\n### Agent-Agnostic Guidance\n\nRegardless of agent, apply self-improvement when you:\n\n1. **Discover something non-obvious** - solution wasn't immediate\n2. **Correct yourself** - initial approach was wrong\n3. **Learn project conventions** - discovered undocumented patterns\n4. **Hit unexpected errors** - especially if diagnosis was difficult\n5. **Find better approaches** - improved on your original solution\n\n### Copilot Chat Integration\n\nFor Copilot users, add this to your prompts when relevant:\n\n> After completing this task, evaluate if any learnings should be logged to `.learnings/` using the self-improvement skill format.\n\nOr use quick prompts:\n- \"Log this to learnings\"\n- \"Create a skill from this solution\"\n- \"Check .learnings/ for related issues\"\n"}],"isError":false,"timestamp":1773498577703}}
{"type":"message","id":"627436ed","parentId":"6b22e736","timestamp":"2026-03-14T14:29:50.239Z","message":{"role":"assistant","content":[{"type":"text","text":"根据 SKILL.md，这个技能的 hook 机制主要有以下几种：\n\n## 1. OpenClaw Hook（推荐）\n\n```bash\n# 复制 hook 到 OpenClaw hooks 目录\ncp -r hooks/openclaw ~/.openclaw/hooks/self-improvement\n\n# 启用它\nopenclaw hooks enable self-improvement\n```\n\n这个 hook 会在每个 session 开始时自动注入提醒，让你记录学习/错误。\n\n## 2. Claude Code / Codex Hook\n\n在 `.claude/settings.json` 或 `.codex/settings.json` 中配置：\n\n**基础版**（每次提交后提醒评估学习）：\n```json\n{\n  \"hooks\": {\n    \"UserPromptSubmit\": [{\n      \"matcher\": \"\",\n      \"hooks\": [{\n        \"type\": \"command\",\n        \"command\": \"./skills/self-improvement/scripts/activator.sh\"\n      }]\n    }]\n  }\n}\n```\n\n**完整版**（额外检测 Bash 命令错误）：\n```json\n{\n  \"hooks\": {\n    \"UserPromptSubmit\": [{\n      \"matcher\": \"\",\n      \"hooks\": [{\n        \"type\": \"command\",\n        \"command\": \"./skills/self-improvement/scripts/activator.sh\"\n      }]\n    }],\n    \"PostToolUse\": [{\n      \"matcher\": \"Bash\",\n      \"hooks\": [{\n        \"type\": \"command\",\n        \"command\": \"./skills/self-improvement/scripts/error-detector.sh\"\n      }]\n    }]\n  }\n}\n```\n\n## 3. Hook 脚本说明\n\n| 脚本 | Hook 类型 | 作用 |\n|------|-----------|------|\n| `scripts/activator.sh` | UserPromptSubmit | 任务完成后提醒评估学习 |\n| `scripts/error-detector.sh` | PostToolUse (Bash) | 命令出错时触发记录 |\n\n## 4. 实际工作流程\n\nHook 机制的核心是**自动提醒**，而不是自动记录。流程是：\n\n1. **触发**：Hook 检测到任务完成/错误发生\n2. **提醒**：向 agent 发送提示（如 `SELF_IMPROVEMENT_REMINDER.md` 的内容）\n3. **评估**：Agent 判断是否需要记录\n4. **记录**：如果需要，手动写入 `.learnings/` 下的对应文件\n\n## 5. 当前你的配置\n\n我看到你的 workspace 里已经有：\n- `SELF_IMPROVEMENT_REMINDER.md` - 提醒文件\n- `RECENT_LEARNINGS.md` - 自动注入最近的学习记录\n\n但没有看到 `hooks/` 目录的实际脚本文件。如果你想启用自动 hook，需要确认 `~/.openclaw/hooks/` 目录下是否有 `self-improvement` 文件夹和相关脚本。\n\n需要我帮你检查一下 hook 的实际安装状态吗？"}],"api":"openai-completions","provider":"bailian","model":"kimi-k2.5","usage":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"totalTokens":0,"cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"total":0}},"stopReason":"stop","timestamp":1773498577706}}
{"type":"message","id":"aa99156c","parentId":"627436ed","timestamp":"2026-03-14T14:32:01.858Z","message":{"role":"user","content":[{"type":"text","text":"Sender (untrusted metadata):\n```json\n{\n  \"label\": \"openclaw-tui (gateway-client)\",\n  \"id\": \"gateway-client\",\n  \"name\": \"openclaw-tui\",\n  \"username\": \"openclaw-tui\"\n}\n```\n\n[Sat 2026-03-14 22:32 GMT+8] 看一下你的self-improvement 的hook实际情况"}],"timestamp":1773498721856}}
{"type":"message","id":"4be316cc","parentId":"aa99156c","timestamp":"2026-03-14T14:32:06.509Z","message":{"role":"assistant","content":[{"type":"toolCall","id":"function.exec:1","name":"exec","arguments":{"command":"ls -la ~/.openclaw/hooks/ 2>/dev/null || echo \"hooks目录不存在\"","host":"gateway"}},{"type":"toolCall","id":"function.exec:2","name":"exec","arguments":{"command":"ls -la ~/.openclaw/workspace/skills/self-improving-agent/ 2>/dev/null || echo \"技能目录不存在\"","host":"gateway"}},{"type":"toolCall","id":"function.exec:3","name":"exec","arguments":{"command":"ls -la ~/.openclaw/workspace/skills/self-improving-agent/hooks/ 2>/dev/null || echo \"技能hooks目录不存在\"","host":"gateway"}},{"type":"toolCall","id":"function.exec:4","name":"exec","arguments":{"command":"ls -la ~/.openclaw/workspace/skills/self-improving-agent/scripts/ 2>/dev/null || echo \"scripts目录不存在\"","host":"gateway"}}],"api":"openai-completions","provider":"bailian","model":"kimi-k2.5","usage":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"totalTokens":0,"cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"total":0}},"stopReason":"toolUse","timestamp":1773498721857}}
{"type":"message","id":"0674cdcc","parentId":"4be316cc","timestamp":"2026-03-14T14:32:06.567Z","message":{"role":"toolResult","toolCallId":"function.exec:1","toolName":"exec","content":[{"type":"text","text":"{\n  \"status\": \"error\",\n  \"tool\": \"exec\",\n  \"error\": \"exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow).\"\n}"}],"details":{"status":"error","tool":"exec","error":"exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow)."},"isError":false,"timestamp":1773498726564}}
{"type":"message","id":"5326f8d9","parentId":"0674cdcc","timestamp":"2026-03-14T14:32:06.579Z","message":{"role":"toolResult","toolCallId":"function.exec:2","toolName":"exec","content":[{"type":"text","text":"{\n  \"status\": \"error\",\n  \"tool\": \"exec\",\n  \"error\": \"exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow).\"\n}"}],"details":{"status":"error","tool":"exec","error":"exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow)."},"isError":false,"timestamp":1773498726567}}
{"type":"message","id":"edaca475","parentId":"5326f8d9","timestamp":"2026-03-14T14:32:06.582Z","message":{"role":"toolResult","toolCallId":"function.exec:3","toolName":"exec","content":[{"type":"text","text":"{\n  \"status\": \"error\",\n  \"tool\": \"exec\",\n  \"error\": \"exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow).\"\n}"}],"details":{"status":"error","tool":"exec","error":"exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow)."},"isError":false,"timestamp":1773498726570}}
{"type":"message","id":"8f1237a3","parentId":"edaca475","timestamp":"2026-03-14T14:32:06.585Z","message":{"role":"toolResult","toolCallId":"function.exec:4","toolName":"exec","content":[{"type":"text","text":"{\n  \"status\": \"error\",\n  \"tool\": \"exec\",\n  \"error\": \"exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow).\"\n}"}],"details":{"status":"error","tool":"exec","error":"exec host not allowed (requested gateway; configure tools.exec.host=sandbox to allow)."},"isError":false,"timestamp":1773498726579}}
{"type":"message","id":"ab7f78ee","parentId":"8f1237a3","timestamp":"2026-03-14T14:32:10.894Z","message":{"role":"assistant","content":[{"type":"toolCall","id":"function.exec:5","name":"exec","arguments":{"command":"ls -la ~/.openclaw/hooks/ 2>/dev/null || echo \"hooks目录不存在\""}},{"type":"toolCall","id":"function.exec:6","name":"exec","arguments":{"command":"ls -la ~/.openclaw/workspace/skills/self-improving-agent/ 2>/dev/null || echo \"技能目录不存在\""}},{"type":"toolCall","id":"function.exec:7","name":"exec","arguments":{"command":"ls -la ~/.openclaw/workspace/skills/self-improving-agent/hooks/ 2>/dev/null || echo \"技能hooks目录不存在\""}},{"type":"toolCall","id":"function.exec:8","name":"exec","arguments":{"command":"ls -la ~/.openclaw/workspace/skills/self-improving-agent/scripts/ 2>/dev/null || echo \"scripts目录不存在\""}}],"api":"openai-completions","provider":"bailian","model":"kimi-k2.5","usage":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"totalTokens":0,"cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"total":0}},"stopReason":"toolUse","timestamp":1773498726581}}
{"type":"message","id":"8c08cb09","parentId":"ab7f78ee","timestamp":"2026-03-14T14:32:10.923Z","message":{"role":"toolResult","toolCallId":"function.exec:5","toolName":"exec","content":[{"type":"text","text":"total 0\ndrwx------@  3 whope  staff   96 Mar 13 23:20 .\ndrwx------@ 27 whope  staff  864 Mar 14 11:05 ..\ndrwx------@  4 whope  staff  128 Mar 14 21:41 self-improvement"}],"details":{"status":"completed","exitCode":0,"durationMs":21,"aggregated":"total 0\ndrwx------@  3 whope  staff   96 Mar 13 23:20 .\ndrwx------@ 27 whope  staff  864 Mar 14 11:05 ..\ndrwx------@  4 whope  staff  128 Mar 14 21:41 self-improvement","cwd":"/Users/whope/.openclaw/workspace"},"isError":false,"timestamp":1773498730919}}
{"type":"message","id":"ce5f5d2f","parentId":"8c08cb09","timestamp":"2026-03-14T14:32:10.937Z","message":{"role":"toolResult","toolCallId":"function.exec:6","toolName":"exec","content":[{"type":"text","text":"total 48\ndrwx------@  9 whope  staff    288 Mar 13 22:55 .\ndrwx------@ 10 whope  staff    320 Mar 14 00:21 ..\ndrwx------@  5 whope  staff    160 Mar 13 22:24 .learnings\n-rw-------@  1 whope  staff  19375 Mar 14 15:49 SKILL.md\n-rw-------@  1 whope  staff    139 Mar 13 22:24 _meta.json\ndrwx------@  4 whope  staff    128 Mar 13 22:24 assets\ndrwx------@  3 whope  staff     96 Mar 13 22:24 hooks\ndrwx------@  5 whope  staff    160 Mar 13 22:24 references\ndrwx------@  5 whope  staff    160 Mar 13 22:24 scripts"}],"details":{"status":"completed","exitCode":0,"durationMs":14,"aggregated":"total 48\ndrwx------@  9 whope  staff    288 Mar 13 22:55 .\ndrwx------@ 10 whope  staff    320 Mar 14 00:21 ..\ndrwx------@  5 whope  staff    160 Mar 13 22:24 .learnings\n-rw-------@  1 whope  staff  19375 Mar 14 15:49 SKILL.md\n-rw-------@  1 whope  staff    139 Mar 13 22:24 _meta.json\ndrwx------@  4 whope  staff    128 Mar 13 22:24 assets\ndrwx------@  3 whope  staff     96 Mar 13 22:24 hooks\ndrwx------@  5 whope  staff    160 Mar 13 22:24 references\ndrwx------@  5 whope  staff    160 Mar 13 22:24 scripts","cwd":"/Users/whope/.openclaw/workspace"},"isError":false,"timestamp":1773498730934}}
{"type":"message","id":"8ac18e16","parentId":"ce5f5d2f","timestamp":"2026-03-14T14:32:10.946Z","message":{"role":"toolResult","toolCallId":"function.exec:7","toolName":"exec","content":[{"type":"text","text":"total 0\ndrwx------@ 3 whope  staff   96 Mar 13 22:24 .\ndrwx------@ 9 whope  staff  288 Mar 13 22:55 ..\ndrwx------@ 5 whope  staff  160 Mar 14 19:31 openclaw"}],"details":{"status":"completed","exitCode":0,"durationMs":9,"aggregated":"total 0\ndrwx------@ 3 whope  staff   96 Mar 13 22:24 .\ndrwx------@ 9 whope  staff  288 Mar 13 22:55 ..\ndrwx------@ 5 whope  staff  160 Mar 14 19:31 openclaw","cwd":"/Users/whope/.openclaw/workspace"},"isError":false,"timestamp":1773498730944}}
{"type":"message","id":"a3994957","parentId":"8ac18e16","timestamp":"2026-03-14T14:32:10.954Z","message":{"role":"toolResult","toolCallId":"function.exec:8","toolName":"exec","content":[{"type":"text","text":"total 32\ndrwx------@ 5 whope  staff   160 Mar 13 22:24 .\ndrwx------@ 9 whope  staff   288 Mar 13 22:55 ..\n-rw-------@ 1 whope  staff   680 Mar 13 22:24 activator.sh\n-rw-------@ 1 whope  staff  1317 Mar 13 22:24 error-detector.sh\n-rw-------@ 1 whope  staff  5293 Mar 13 22:24 extract-skill.sh"}],"details":{"status":"completed","exitCode":0,"durationMs":8,"aggregated":"total 32\ndrwx------@ 5 whope  staff   160 Mar 13 22:24 .\ndrwx------@ 9 whope  staff   288 Mar 13 22:55 ..\n-rw-------@ 1 whope  staff   680 Mar 13 22:24 activator.sh\n-rw-------@ 1 whope  staff  1317 Mar 13 22:24 error-detector.sh\n-rw-------@ 1 whope  staff  5293 Mar 13 22:24 extract-skill.sh","cwd":"/Users/whope/.openclaw/workspace"},"isError":false,"timestamp":1773498730952}}
{"type":"message","id":"ac1c5b4a","parentId":"a3994957","timestamp":"2026-03-14T14:32:15.706Z","message":{"role":"assistant","content":[{"type":"toolCall","id":"function.exec:9","name":"exec","arguments":{"command":"ls -la ~/.openclaw/hooks/self-improvement/"}},{"type":"toolCall","id":"function.exec:10","name":"exec","arguments":{"command":"ls -la ~/.openclaw/workspace/skills/self-improving-agent/hooks/openclaw/"}},{"type":"toolCall","id":"function.read:11","name":"read","arguments":{"file_path":"/Users/whope/.openclaw/workspace/skills/self-improving-agent/scripts/activator.sh"}},{"type":"toolCall","id":"function.read:12","name":"read","arguments":{"file_path":"/Users/whope/.openclaw/workspace/skills/self-improving-agent/scripts/error-detector.sh"}}],"api":"openai-completions","provider":"bailian","model":"kimi-k2.5","usage":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"totalTokens":0,"cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"total":0}},"stopReason":"toolUse","timestamp":1773498730953}}
{"type":"message","id":"76093104","parentId":"ac1c5b4a","timestamp":"2026-03-14T14:32:15.725Z","message":{"role":"toolResult","toolCallId":"function.exec:9","toolName":"exec","content":[{"type":"text","text":"total 96\ndrwx------@ 4 whope  staff    128 Mar 14 21:41 .\ndrwx------@ 3 whope  staff     96 Mar 13 23:20 ..\n-rw-------@ 1 whope  staff   2292 Mar 14 21:39 HOOK.md\n-rw-r--r--@ 1 whope  staff  41311 Mar 14 21:41 handler.js"}],"details":{"status":"completed","exitCode":0,"durationMs":14,"aggregated":"total 96\ndrwx------@ 4 whope  staff    128 Mar 14 21:41 .\ndrwx------@ 3 whope  staff     96 Mar 13 23:20 ..\n-rw-------@ 1 whope  staff   2292 Mar 14 21:39 HOOK.md\n-rw-r--r--@ 1 whope  staff  41311 Mar 14 21:41 handler.js","cwd":"/Users/whope/.openclaw/workspace"},"isError":false,"timestamp":1773498735721}}
{"type":"message","id":"165b6b3e","parentId":"76093104","timestamp":"2026-03-14T14:32:15.737Z","message":{"role":"toolResult","toolCallId":"function.exec:10","toolName":"exec","content":[{"type":"text","text":"total 64\ndrwx------@ 5 whope  staff    160 Mar 14 19:31 .\ndrwx------@ 3 whope  staff     96 Mar 13 22:24 ..\n-rw-------@ 1 whope  staff   1032 Mar 14 19:31 HOOK.md\n-rw-r--r--@ 1 whope  staff  11856 Mar 14 19:33 handler.js\n-rw-r--r--@ 1 whope  staff  12976 Mar 14 19:34 handler.ts"}],"details":{"status":"completed","exitCode":0,"durationMs":11,"aggregated":"total 64\ndrwx------@ 5 whope  staff    160 Mar 14 19:31 .\ndrwx------@ 3 whope  staff     96 Mar 13 22:24 ..\n-rw-------@ 1 whope  staff   1032 Mar 14 19:31 HOOK.md\n-rw-r--r--@ 1 whope  staff  11856 Mar 14 19:33 handler.js\n-rw-r--r--@ 1 whope  staff  12976 Mar 14 19:34 handler.ts","cwd":"/Users/whope/.openclaw/workspace"},"isError":false,"timestamp":1773498735733}}
{"type":"message","id":"fa24e928","parentId":"165b6b3e","timestamp":"2026-03-14T14:32:15.744Z","message":{"role":"toolResult","toolCallId":"function.read:11","toolName":"read","content":[{"type":"text","text":"#!/bin/bash\n# Self-Improvement Activator Hook\n# Triggers on UserPromptSubmit to remind Claude about learning capture\n# Keep output minimal (~50-100 tokens) to minimize overhead\n\nset -e\n\n# Output reminder as system context\ncat << 'EOF'\n<self-improvement-reminder>\nAfter completing this task, evaluate if extractable knowledge emerged:\n- Non-obvious solution discovered through investigation?\n- Workaround for unexpected behavior?\n- Project-specific pattern learned?\n- Error required debugging to resolve?\n\nIf yes: Log to .learnings/ using the self-improvement skill format.\nIf high-value (recurring, broadly applicable): Consider skill extraction.\n</self-improvement-reminder>\nEOF\n"}],"isError":false,"timestamp":1773498735742}}
{"type":"message","id":"cd101043","parentId":"fa24e928","timestamp":"2026-03-14T14:32:15.749Z","message":{"role":"toolResult","toolCallId":"function.read:12","toolName":"read","content":[{"type":"text","text":"#!/bin/bash\n# Self-Improvement Error Detector Hook\n# Triggers on PostToolUse for Bash to detect command failures\n# Reads CLAUDE_TOOL_OUTPUT environment variable\n\nset -e\n\n# Check if tool output indicates an error\n# CLAUDE_TOOL_OUTPUT contains the result of the tool execution\nOUTPUT=\"${CLAUDE_TOOL_OUTPUT:-}\"\n\n# Patterns indicating errors (case-insensitive matching)\nERROR_PATTERNS=(\n    \"error:\"\n    \"Error:\"\n    \"ERROR:\"\n    \"failed\"\n    \"FAILED\"\n    \"command not found\"\n    \"No such file\"\n    \"Permission denied\"\n    \"fatal:\"\n    \"Exception\"\n    \"Traceback\"\n    \"npm ERR!\"\n    \"ModuleNotFoundError\"\n    \"SyntaxError\"\n    \"TypeError\"\n    \"exit code\"\n    \"non-zero\"\n)\n\n# Check if output contains any error pattern\ncontains_error=false\nfor pattern in \"${ERROR_PATTERNS[@]}\"; do\n    if [[ \"$OUTPUT\" == *\"$pattern\"* ]]; then\n        contains_error=true\n        break\n    fi\ndone\n\n# Only output reminder if error detected\nif [ \"$contains_error\" = true ]; then\n    cat << 'EOF'\n<error-detected>\nA command error was detected. Consider logging this to .learnings/ERRORS.md if:\n- The error was unexpected or non-obvious\n- It required investigation to resolve\n- It might recur in similar contexts\n- The solution could benefit future sessions\n\nUse the self-improvement skill format: [ERR-YYYYMMDD-XXX]\n</error-detected>\nEOF\nfi\n"}],"isError":false,"timestamp":1773498735747}}
{"type":"message","id":"65ab299e","parentId":"cd101043","timestamp":"2026-03-14T14:32:18.175Z","message":{"role":"assistant","content":[{"type":"toolCall","id":"function.read:13","name":"read","arguments":{"file_path":"/Users/whope/.openclaw/hooks/self-improvement/HOOK.md"}},{"type":"toolCall","id":"function.read:14","name":"read","arguments":{"file_path":"/Users/whope/.openclaw/workspace/skills/self-improving-agent/hooks/openclaw/HOOK.md"}}],"api":"openai-completions","provider":"bailian","model":"kimi-k2.5","usage":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"totalTokens":0,"cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"total":0}},"stopReason":"toolUse","timestamp":1773498735748}}
{"type":"message","id":"66ec924b","parentId":"65ab299e","timestamp":"2026-03-14T14:32:18.184Z","message":{"role":"toolResult","toolCallId":"function.read:13","toolName":"read","content":[{"type":"text","text":"---\nname: self-improvement\ndescription: \"Auto-search past learnings, auto-maintain .learnings/ files, inject reminders, and backfill tool failures from transcripts\"\nmetadata: {\"openclaw\":{\"emoji\":\"🧠\",\"events\":[\"agent:bootstrap\",\"message:preprocessed\"]}}\n---\n\n# Self-Improvement Hook\n\n自动搜索经验、自动维护经验、注入提醒、回填工具错误。\n\n## What It Does\n\n### 1. Bootstrap (`agent:bootstrap`)\n- **注入提醒**: 添加 `SELF_IMPROVEMENT_REMINDER.md` 到 bootstrap context\n- **扫描错误**: 回扫 session transcript，自动记录未记录的工具错误\n- **自动维护** (每 24 小时): 合并重复错误、归档 >30 天旧条目、淘汰 >90 天归档、标记 promote 候选\n- **注入经验**: 读取 `.learnings/` 最近条目，注入 `RECENT_LEARNINGS.md` 虚拟文件\n\n### 2. Message Preprocessed (`message:preprocessed`)\n- **扫描错误**: 回扫 transcript 补录新错误\n- **关键词搜索**: 从用户消息提取关键词，搜索历史经验，将相关条目注入消息上下文\n\n### 3. 复现追踪\n- 新错误先检查是否已有同 pattern 的条目\n- 已有则更新 `Recurrence-Count` 和 `Last-Seen`，不新建条目\n- 复现 >= 3 次的条目自动标记为 Promotion Candidate\n\n## Auto-Maintenance Tasks\n\n| Task | Trigger | Threshold |\n|------|---------|-----------|\n| 合并重复错误 | Bootstrap (24h) | 同 tool + 相似 error pattern |\n| 归档旧条目 | Bootstrap (24h) | Status: pending, >30 天 |\n| 淘汰过期归档 | Bootstrap (24h) | Status: archived, >90 天 |\n| 标记 Promote | Bootstrap (24h) | Recurrence-Count >= 3 |\n| 备份 | 每次维护前 | 保留最近 5 份 |\n\n## Files\n\n| File | Purpose |\n|------|---------|\n| `handler.js` | 所有逻辑的单文件实现 |\n| `HOOK.md` | Hook 元数据和文档 |\n\n## Data Locations\n\n- 错误日志: `~/.openclaw/workspace/.learnings/ERRORS.md`\n- 学习记录: `~/.openclaw/workspace/.learnings/LEARNINGS.md`\n- 功能请求: `~/.openclaw/workspace/.learnings/FEATURE_REQUESTS.md`\n- 状态文件: `~/.openclaw/workspace/.learnings/.self-improvement-state.json`\n- 维护备份: `~/.openclaw/workspace/.learnings/.backup/`\n- Debug 日志: `~/.openclaw-hook-debug.log`\n\n## Configuration\n\n无需额外配置。启用:\n\n```bash\nopenclaw hooks enable self-improvement\n```\n"}],"isError":false,"timestamp":1773498738181}}
{"type":"message","id":"97e8def3","parentId":"66ec924b","timestamp":"2026-03-14T14:32:18.193Z","message":{"role":"toolResult","toolCallId":"function.read:14","toolName":"read","content":[{"type":"text","text":"---\nname: self-improvement\ndescription: \"Injects self-improvement reminders and backfills unlogged tool failures from session transcripts\"\nmetadata: {\"openclaw\":{\"emoji\":\"🧠\",\"events\":[\"agent:bootstrap\",\"message:preprocessed\"]}}\n---\n\n# Self-Improvement Hook\n\nInjects a reminder during bootstrap and backfills unlogged tool failures from the session transcript.\n\n## What It Does\n\n- Fires on `agent:bootstrap` (before workspace files are injected)\n- Adds a reminder block to check `.learnings/` for relevant entries\n- Prompts the agent to log corrections, errors, and discoveries\n- On `message:preprocessed`, scans the current transcript for failed tool calls not yet logged\n\n## Why transcript backfill\n\nOpenClaw internal hooks do not expose a native `tool:complete` event.\nTo keep automatic error logging working, this hook backfills failed tool results\nfrom the transcript on the next inbound message or bootstrap cycle.\n\n## Configuration\n\nNo configuration needed. Enable with:\n\n```bash\nopenclaw hooks enable self-improvement\n```\n"}],"isError":false,"timestamp":1773498738189}}
{"type":"message","id":"164bc20d","parentId":"97e8def3","timestamp":"2026-03-14T14:32:34.338Z","message":{"role":"assistant","content":[{"type":"text","text":"好的，这是你的 self-improvement hook 的实际情况：\n\n## 目录结构\n\n```\n~/.openclaw/hooks/self-improvement/          # 已启用的 hook\n├── HOOK.md                                  # Hook 元数据和文档（中文版）\n└── handler.js                               # 实际执行逻辑（41KB）\n\n~/.openclaw/workspace/skills/self-improving-agent/\n├── SKILL.md                                 # 技能文档\n├── hooks/\n│   └── openclaw/                            # 原始 hook 文件\n│       ├── HOOK.md                          # Hook 文档（英文版）\n│       ├── handler.js                       # TypeScript 编译后的\n│       └── handler.ts                       # TypeScript 源码\n├── scripts/                                 # Claude/Codex 用的脚本\n│   ├── activator.sh                         # 任务完成提醒\n│   ├── error-detector.sh                    # Bash 错误检测\n│   └── extract-skill.sh                     # 提取技能脚本\n└── .learnings/                              # 实际存储学习记录\n    ├── ERRORS.md\n    ├── LEARNINGS.md\n    └── FEATURE_REQUESTS.md\n```\n\n## Hook 工作机制\n\n你的 hook 监听两个事件：\n\n### 1. `agent:bootstrap`（会话启动时）\n- **注入提醒**：添加 `SELF_IMPROVEMENT_REMINDER.md` 到 context\n- **扫描错误**：回扫 session transcript，自动记录未记录的工具错误\n- **自动维护**（每 24 小时）：\n  - 合并重复错误\n  - 归档 >30 天的旧条目\n  - 淘汰 >90 天的归档\n  - 标记 Recurrence-Count >= 3 的 promote 候选\n- **注入经验**：读取 `.learnings/` 最近条目，注入 `RECENT_LEARNINGS.md`\n\n### 2. `message:preprocessed`（每次消息处理后）\n- **扫描错误**：回扫 transcript 补录新错误\n- **关键词搜索**：从用户消息提取关键词，搜索历史经验，将相关条目注入上下文\n\n## 复现追踪机制\n\n- 新错误先检查是否已有同 pattern 的条目\n- 已有则更新 `Recurrence-Count` 和 `Last-Seen`，不新建条目\n- 复现 >= 3 次的条目自动标记为 Promotion Candidate\n\n## 数据文件位置\n\n| 文件 | 用途 |\n|------|------|\n| `~/.openclaw/workspace/.learnings/ERRORS.md` | 错误日志 |\n| `~/.openclaw/workspace/.learnings/LEARNINGS.md` | 学习记录 |\n| `~/.openclaw/workspace/.learnings/FEATURE_REQUESTS.md` | 功能请求 |\n| `~/.openclaw/workspace/.learnings/.self-improvement-state.json` | 状态文件 |\n| `~/.openclaw/workspace/.learnings/.backup/` | 维护备份（保留最近 5 份） |\n| `~/.openclaw-hook-debug.log` | Debug 日志 |\n\n## 当前状态\n\nHook 已启用（在 `~/.openclaw/hooks/self-improvement/`），每次会话启动时你会看到：\n- `SELF_IMPROVEMENT_REMINDER.md` 注入\n- `RECENT_LEARNINGS.md` 显示最近的错误（你现在看到的 ERR-20260314-xxx 就是从这里来的）\n\n需要我查看一下 handler.js 的具体实现细节吗？或者看看 `.learnings/` 目录里的实际内容？"}],"api":"openai-completions","provider":"bailian","model":"kimi-k2.5","usage":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"totalTokens":0,"cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"total":0}},"stopReason":"stop","timestamp":1773498738192}}
{"type":"message","id":"15ad3977","parentId":"164bc20d","timestamp":"2026-03-14T14:33:36.113Z","message":{"role":"user","content":[{"type":"text","text":"Sender (untrusted metadata):\n```json\n{\n  \"label\": \"openclaw-tui (gateway-client)\",\n  \"id\": \"gateway-client\",\n  \"name\": \"openclaw-tui\",\n  \"username\": \"openclaw-tui\"\n}\n```\n\n[Sat 2026-03-14 22:33 GMT+8] elite-longterm-memory 在生效吗，他的机制和你的内置记忆机制有冲突吗"}],"timestamp":1773498816111}}
{"type":"message","id":"0920392c","parentId":"15ad3977","timestamp":"2026-03-14T14:33:40.135Z","message":{"role":"assistant","content":[{"type":"toolCall","id":"function.exec:15","name":"exec","arguments":{"command":"ls -la ~/.openclaw/hooks/ 2>/dev/null"}},{"type":"toolCall","id":"function.exec:16","name":"exec","arguments":{"command":"ls -la ~/.openclaw/workspace/skills/elite-longterm-memory/ 2>/dev/null || echo \"elite-longterm-memory 技能不存在\""}},{"type":"toolCall","id":"function.exec:17","name":"exec","arguments":{"command":"ls -la ~/.openclaw/workspace/.learnings/ 2>/dev/null"}}],"api":"openai-completions","provider":"bailian","model":"kimi-k2.5","usage":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"totalTokens":0,"cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0,"total":0}},"stopReason":"toolUse","timestamp":1773498816112}}
{"type":"message","id":"e8555408","parentId":"0920392c","timestamp":"2026-03-14T14:33:40.158Z","message":{"role":"toolResult","toolCallId":"function.exec:15","toolName":"exec","content":[{"type":"text","text":"total 0\ndrwx------@  3 whope  staff   96 Mar 13 23:20 .\ndrwx------@ 27 whope  staff  864 Mar 14 11:05 ..\ndrwx------@  4 whope  staff  128 Mar 14 21:41 self-improvement"}],"details":{"status":"completed","exitCode":0,"durationMs":18,"aggregated":"total 0\ndrwx------@  3 whope  staff   96 Mar 13 23:20 .\ndrwx------@ 27 whope  staff  864 Mar 14 11:05 ..\ndrwx------@  4 whope  staff  128 Mar 14 21:41 self-improvement","cwd":"/Users/whope/.openclaw/workspace"},"isError":false,"timestamp":1773498820154}}
{"type":"message","id":"891e3661","parentId":"e8555408","timestamp":"2026-03-14T14:33:40.172Z","message":{"role":"toolResult","toolCallId":"function.exec:16","toolName":"exec","content":[{"type":"text","text":"total 64\ndrwx------@  7 whope  staff    224 Mar 14 00:21 .\ndrwx------@ 10 whope  staff    320 Mar 14 00:21 ..\n-rw-------@  1 whope  staff   5593 Mar 14 00:21 README.md\n-rw-------@  1 whope  staff  13897 Mar 14 01:59 SKILL.md\n-rw-------@  1 whope  staff    140 Mar 14 00:21 _meta.json\ndrwx------@  3 whope  staff     96 Mar 14 00:21 bin\n-rw-------@  1 whope  staff   1288 Mar 14 00:21 package.json"}],"details":{"status":"completed","exitCode":0,"durationMs":13,"aggregated":"total 64\ndrwx------@  7 whope  staff    224 Mar 14 00:21 .\ndrwx------@ 10 whope  staff    320 Mar 14 00:21 ..\n-rw-------@  1 whope  staff   5593 Mar 14 00:21 README.md\n-rw-------@  1 whope  staff  13897 Mar 14 01:59 SKILL.md\n-rw-------@  1 whope  staff    140 Mar 14 00:21 _meta.json\ndrwx------@  3 whope  staff     96 Mar 14 00:21 bin\n-rw-------@  1 whope  staff   1288 Mar 14 00:21 package.json","cwd":"/Users/whope/.openclaw/workspace"},"isError":false,"timestamp":1773498820168}}

[Showing lines 1-32 of 68 (50.0KB limit). Use offset=33 to continue.]
```

### Context
- Tool: read
- Parameters: {
  "file_path": "/Users/whope/.openclaw/agents/main/sessions/baa90d28-2cce-4268-b8b2-e171dc349e81.jsonl",
  "limit": 200
}
- Session: agent:main:main
- Tool Call ID: function.read:36

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: 823242a7f479e773
- Recurrence-Count: 1
- First-Seen: 2026-03-14
- Last-Seen: 2026-03-14

---
