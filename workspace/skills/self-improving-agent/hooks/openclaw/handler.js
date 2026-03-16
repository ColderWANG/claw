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
