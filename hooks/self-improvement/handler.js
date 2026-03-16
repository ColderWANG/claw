"use strict";

/**
 * Self-Improvement Hook for OpenClaw
 *
 * 1. Injects a reminder during agent bootstrap
 * 2. Backfills unlogged tool failures from session transcripts
 * 3. Auto-searches past learnings and injects relevant context
 * 4. Auto-maintains .learnings/ files (dedup, archive, prune, promote)
 */

const crypto = require("crypto");
const fs = require("fs");
const path = require("path");

// ────────────────────────────────────────────────────────────────
// Constants
// ────────────────────────────────────────────────────────────────

const REMINDER_CONTENT = `## Self-Improvement Reminder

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

Keep entries simple: date, title, what happened, what to do differently.`;

const MAX_TRANSCRIPT_BYTES = 5 * 1024 * 1024;
const MAX_PROCESSED_SIGNATURES = 500;

// Search constants
const RECENT_ENTRIES_PER_FILE = 7;
const MAX_SEARCH_RESULTS = 3;
const MIN_SEARCH_SCORE = 3;
const LEARNINGS_FILES = ["ERRORS.md", "LEARNINGS.md", "FEATURE_REQUESTS.md"];

// Maintenance constants
const MAINTENANCE_INTERVAL_MS = 24 * 3600 * 1000;
const STALE_THRESHOLD_DAYS = 30;
const PRUNE_THRESHOLD_DAYS = 90;
const PROMOTION_RECURRENCE_THRESHOLD = 3;
const MAX_ENTRIES_FOR_MERGE = 200;
const MAX_BACKUPS = 5;

const STOP_WORDS = new Set([
  "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
  "have", "has", "had", "do", "does", "did", "will", "would", "could",
  "should", "may", "might", "can", "shall", "i", "you", "he", "she",
  "it", "we", "they", "me", "him", "her", "us", "them", "my", "your",
  "his", "its", "our", "their", "this", "that", "these", "those",
  "what", "which", "who", "whom", "how", "when", "where", "why",
  "not", "no", "yes", "and", "or", "but", "if", "then", "else",
  "for", "to", "from", "with", "in", "on", "at", "by", "of", "about",
  "please", "help", "want", "need", "just", "like", "also", "very",
  "请", "帮", "我", "的", "了", "吗", "是", "在", "有", "不", "一下",
  "看看", "能", "把", "让", "给", "用", "做", "都", "这", "那",
]);

// ────────────────────────────────────────────────────────────────
// Utility functions (existing)
// ────────────────────────────────────────────────────────────────

function toBeijingTime(date) {
  const d = date instanceof Date ? date : new Date(date);
  const beijingTime = new Date(d.getTime() + 8 * 3600000);
  return beijingTime.toISOString().replace("Z", "+08:00");
}

function debugLog(message, data) {
  try {
    const debugFile = path.join(process.env.HOME || "/tmp", ".openclaw-hook-debug.log");
    const timestamp = toBeijingTime(new Date());
    const logEntry = `[${timestamp}] ${message}\n${data ? JSON.stringify(data, null, 2) : ""}\n\n`;
    fs.appendFileSync(debugFile, logEntry, "utf8");
  } catch {
    // Ignore debug log failures.
  }
}

function safeReadJson(filePath) {
  try {
    return JSON.parse(fs.readFileSync(filePath, "utf8"));
  } catch {
    return null;
  }
}

function resolveStateDir() {
  return process.env.OPENCLAW_STATE_DIR || path.join(process.env.HOME || "/tmp", ".openclaw");
}

function parseAgentIdFromSessionKey(sessionKey) {
  const match = /^agent:([^:]+):/.exec(sessionKey || "");
  return match ? match[1] : "main";
}

function resolveWorkspaceDir(sessionKey) {
  const stateDir = resolveStateDir();
  const configPath = path.join(stateDir, "openclaw.json");
  const cfg = safeReadJson(configPath);
  const agentId = parseAgentIdFromSessionKey(sessionKey);

  const agentList = Array.isArray(cfg?.agents?.list) ? cfg.agents.list : [];
  const agentEntry = agentList.find((entry) => entry && entry.id === agentId);
  if (typeof agentEntry?.workspace === "string" && agentEntry.workspace.trim()) {
    return agentEntry.workspace.trim();
  }
  if (typeof cfg?.agents?.defaults?.workspace === "string" && cfg.agents.defaults.workspace.trim()) {
    return cfg.agents.defaults.workspace.trim();
  }
  return path.join(stateDir, "workspace");
}

function resolveSessionFile(sessionKey) {
  const stateDir = resolveStateDir();
  const agentId = parseAgentIdFromSessionKey(sessionKey);
  const sessionsDir = path.join(stateDir, "agents", agentId, "sessions");
  const storePath = path.join(sessionsDir, "sessions.json");
  const store = safeReadJson(storePath);
  if (!store || typeof store !== "object") {
    return null;
  }

  const entry = store[sessionKey];
  if (!entry || typeof entry !== "object") {
    return null;
  }

  if (typeof entry.sessionFile === "string" && fs.existsSync(entry.sessionFile)) {
    return entry.sessionFile;
  }
  if (typeof entry.sessionId === "string") {
    const candidate = path.join(sessionsDir, `${entry.sessionId}.jsonl`);
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return null;
}

function inferArea(toolName) {
  if (toolName.includes("git") || toolName.includes("github")) return "infra";
  if (toolName.includes("file") || toolName.includes("read") || toolName.includes("write")) return "config";
  if (toolName.includes("exec") || toolName.includes("shell")) return "infra";
  if (toolName.includes("web") || toolName.includes("http")) return "backend";
  return "unknown";
}

function generateErrorId() {
  const date = new Date().toISOString().slice(0, 10).replace(/-/g, "");
  const random = Math.random().toString(36).substring(2, 5).toUpperCase();
  return `ERR-${date}-${random}`;
}

function atomicWriteFile(filePath, content) {
  const tmpPath = filePath + ".tmp." + process.pid + "." + Date.now();
  try {
    fs.writeFileSync(tmpPath, content, "utf8");
    fs.renameSync(tmpPath, filePath);
  } catch (err) {
    try { fs.unlinkSync(tmpPath); } catch { /* ignore */ }
    throw err;
  }
}

// ────────────────────────────────────────────────────────────────
// Markdown parser for .learnings/ files
// ────────────────────────────────────────────────────────────────

/**
 * Split markdown content on `---` separators, respecting code fences.
 */
function splitOnSeparators(content) {
  const lines = content.split("\n");
  const blocks = [];
  let current = [];
  let inCodeFence = false;

  for (const line of lines) {
    if (/^```/.test(line.trimEnd())) {
      inCodeFence = !inCodeFence;
    }
    if (!inCodeFence && /^---\s*$/.test(line)) {
      blocks.push(current.join("\n"));
      current = [];
    } else {
      current.push(line);
    }
  }
  if (current.length > 0) {
    blocks.push(current.join("\n"));
  }
  return blocks;
}

const RE_HEADER = /^## \[([A-Z]+-\d{8}-[A-Z0-9]+)\]\s+(.+)$/m;
const RE_META_FIELD = /^\*\*(\w[\w\s-]*)\*\*:\s*(.+)$/;
const RE_SECTION = /^### (.+)$/;

/**
 * Parse a single entry block into a structured object.
 */
function parseEntryBlock(block) {
  const headerMatch = RE_HEADER.exec(block);
  if (!headerMatch) return null;

  const entry = {
    raw: block,
    id: headerMatch[1],
    title: headerMatch[2].trim(),
    logged: null,
    loggedDate: null,
    priority: null,
    status: null,
    area: null,
    summary: null,
    error: null,
    toolName: null,
    signature: null,
    recurrenceCount: 1,
    firstSeen: null,
    lastSeen: null,
    sections: new Map(),
    _modified: false,
  };

  // Parse meta fields (lines like **Key**: value)
  const lines = block.split("\n");
  for (const line of lines) {
    const metaMatch = RE_META_FIELD.exec(line.trim());
    if (metaMatch) {
      const key = metaMatch[1].trim().toLowerCase();
      const val = metaMatch[2].trim();
      if (key === "logged") { entry.logged = val; try { entry.loggedDate = new Date(val); } catch { /* skip */ } }
      else if (key === "priority") entry.priority = val;
      else if (key === "status") entry.status = val;
      else if (key === "area") entry.area = val;
    }
  }

  // Parse ### sections
  let currentSection = null;
  let sectionLines = [];
  for (const line of lines) {
    const secMatch = RE_SECTION.exec(line.trim());
    if (secMatch) {
      if (currentSection) entry.sections.set(currentSection, sectionLines.join("\n").trim());
      currentSection = secMatch[1].trim();
      sectionLines = [];
    } else if (currentSection) {
      sectionLines.push(line);
    }
  }
  if (currentSection) entry.sections.set(currentSection, sectionLines.join("\n").trim());

  // Extract key fields from sections
  entry.summary = entry.sections.get("Summary") || null;

  const errorSection = entry.sections.get("Error") || "";
  const codeMatch = /```[\s\S]*?\n([\s\S]*?)```/.exec(errorSection);
  entry.error = codeMatch ? codeMatch[1].trim() : errorSection.trim() || null;

  const contextSection = entry.sections.get("Context") || "";
  const toolMatch = /^-\s*Tool:\s*(.+)/m.exec(contextSection);
  entry.toolName = toolMatch ? toolMatch[1].trim() : null;

  const metadataSection = entry.sections.get("Metadata") || "";
  const sigMatch = /^-\s*Signature:\s*(\S+)/m.exec(metadataSection);
  entry.signature = sigMatch ? sigMatch[1] : null;
  const recMatch = /^-\s*Recurrence-Count:\s*(\d+)/m.exec(metadataSection);
  if (recMatch) entry.recurrenceCount = parseInt(recMatch[1], 10);
  const fsMatch = /^-\s*First-Seen:\s*(\S+)/m.exec(metadataSection);
  entry.firstSeen = fsMatch ? fsMatch[1] : null;
  const lsMatch = /^-\s*Last-Seen:\s*(\S+)/m.exec(metadataSection);
  entry.lastSeen = lsMatch ? lsMatch[1] : null;

  return entry;
}

/**
 * Parse a .learnings/ markdown file into preamble + structured entries.
 */
function parseLearningsFile(filePath) {
  if (!fs.existsSync(filePath)) return { preamble: "", entries: [] };
  const content = fs.readFileSync(filePath, "utf8");
  const blocks = splitOnSeparators(content);
  let preamble = "";
  const entries = [];
  let foundFirstEntry = false;

  for (const block of blocks) {
    if (!foundFirstEntry && !RE_HEADER.test(block)) {
      preamble += (preamble ? "\n---\n" : "") + block;
    } else {
      foundFirstEntry = true;
      try {
        const entry = parseEntryBlock(block);
        if (entry) entries.push(entry);
        else if (block.trim()) preamble += "\n---\n" + block; // non-entry block, keep in preamble
      } catch {
        // Unparseable block: preserve verbatim as a pseudo-entry
        entries.push({ raw: block, id: null, _modified: false, recurrenceCount: 1 });
      }
    }
  }
  return { preamble, entries };
}

/**
 * Rebuild a modified entry's raw text from its structured fields.
 */
function rebuildEntryRaw(entry) {
  const lines = [];
  lines.push(`## [${entry.id}] ${entry.title}`);
  lines.push("");
  if (entry.logged) lines.push(`**Logged**: ${entry.logged}`);
  if (entry.priority) lines.push(`**Priority**: ${entry.priority}`);
  if (entry.status) lines.push(`**Status**: ${entry.status}`);
  if (entry.area) lines.push(`**Area**: ${entry.area}`);

  for (const [name, content] of entry.sections) {
    lines.push("");
    lines.push(`### ${name}`);
    if (name === "Metadata") {
      // Rebuild metadata with updated fields
      const metaLines = content.split("\n");
      const seen = new Set();
      for (const ml of metaLines) {
        if (/^-\s*Recurrence-Count:/m.test(ml)) { seen.add("rc"); lines.push(`- Recurrence-Count: ${entry.recurrenceCount}`); }
        else if (/^-\s*First-Seen:/m.test(ml)) { seen.add("fs"); lines.push(`- First-Seen: ${entry.firstSeen || new Date().toISOString().slice(0, 10)}`); }
        else if (/^-\s*Last-Seen:/m.test(ml)) { seen.add("ls"); lines.push(`- Last-Seen: ${entry.lastSeen || new Date().toISOString().slice(0, 10)}`); }
        else lines.push(ml);
      }
      // Add missing fields
      if (!seen.has("rc")) lines.push(`- Recurrence-Count: ${entry.recurrenceCount}`);
      if (!seen.has("fs")) lines.push(`- First-Seen: ${entry.firstSeen || new Date().toISOString().slice(0, 10)}`);
      if (!seen.has("ls")) lines.push(`- Last-Seen: ${entry.lastSeen || new Date().toISOString().slice(0, 10)}`);
    } else {
      lines.push(content);
    }
  }
  return lines.join("\n");
}

/**
 * Serialize preamble + entries back to markdown.
 */
function serializeEntries(preamble, entries) {
  let out = preamble.trimEnd() + "\n";
  for (const entry of entries) {
    if (!entry.id && entry.raw) {
      out += "\n" + entry.raw.trim() + "\n\n---\n";
      continue;
    }
    if (entry._modified) {
      out += "\n" + rebuildEntryRaw(entry) + "\n\n---\n";
    } else {
      out += "\n" + entry.raw.trim() + "\n\n---\n";
    }
  }
  return out;
}

// ────────────────────────────────────────────────────────────────
// Auto-search: keyword extraction and entry search
// ────────────────────────────────────────────────────────────────

function extractKeywords(text) {
  if (!text || typeof text !== "string") return [];
  const keywords = new Set();

  // Extract tool names
  const toolRe = /\b(read|write|exec|bash|git|grep|glob|web_fetch|sessions_\w+|curl|npm|pip|docker|openclaw|mcporter)\b/gi;
  for (const m of text.matchAll(toolRe)) keywords.add(m[1].toLowerCase());

  // Extract error patterns
  const errRe = /\b(ENOENT|EPERM|EACCES|TypeError|SyntaxError|ReferenceError|NameError|ImportError|ECONNREFUSED)\b/gi;
  for (const m of text.matchAll(errRe)) keywords.add(m[1].toLowerCase());

  // Extract file extensions / paths
  const pathRe = /[\w/.-]+\.\w{1,5}\b/g;
  for (const m of text.matchAll(pathRe)) {
    const base = path.basename(m[0]).toLowerCase();
    if (base.length >= 3) keywords.add(base);
  }

  // Extract entry IDs
  const idRe = /\b[A-Z]+-\d{8}-[A-Z0-9]+\b/g;
  for (const m of text.matchAll(idRe)) keywords.add(m[0]);

  // Split remaining words
  const words = text
    .replace(/[`#*\[\](){}|\\<>]/g, " ")
    .split(/[\s,;:!?。，；：！？]+/)
    .map((w) => w.toLowerCase().trim())
    .filter((w) => w.length >= 2 && !STOP_WORDS.has(w) && !/^\d+$/.test(w));
  for (const w of words) keywords.add(w);

  return Array.from(keywords).slice(0, 15);
}

function scoreEntry(entry, keywords) {
  if (!entry.id) return 0;
  const searchable = [
    entry.id, entry.title, entry.summary, entry.error, entry.toolName, entry.area,
  ].filter(Boolean).join(" ").toLowerCase();

  let score = 0;
  for (const kw of keywords) {
    const kwLower = kw.toLowerCase();
    if (entry.id && entry.id === kw) score += 10;
    if (entry.toolName && entry.toolName.toLowerCase().includes(kwLower)) score += 5;
    if (entry.error && entry.error.toLowerCase().includes(kwLower)) score += 3;
    if (entry.summary && entry.summary.toLowerCase().includes(kwLower)) score += 3;
    if (entry.title && entry.title.toLowerCase().includes(kwLower)) score += 2;
    else if (searchable.includes(kwLower)) score += 1;
  }
  return score;
}

function searchAllEntries(workspaceDir, keywords) {
  if (!keywords || keywords.length === 0) return [];
  const results = [];
  for (const file of LEARNINGS_FILES) {
    const filePath = path.join(workspaceDir, ".learnings", file);
    try {
      const { entries } = parseLearningsFile(filePath);
      for (const entry of entries) {
        if (entry.status === "archived") continue;
        const score = scoreEntry(entry, keywords);
        if (score >= MIN_SEARCH_SCORE) {
          results.push({ ...entry, _score: score, _sourceFile: file });
        }
      }
    } catch { /* skip unreadable files */ }
  }
  results.sort((a, b) => b._score - a._score);
  return results.slice(0, MAX_SEARCH_RESULTS);
}

function formatSearchResults(results) {
  if (!results || results.length === 0) return null;
  const lines = ["<past-learnings>", "以下是与当前消息相关的历史经验记录：", ""];
  for (const r of results) {
    const fix = r.sections?.get("Suggested Fix") || "";
    const firstFixLine = fix.split("\n")[0]?.trim() || "";
    lines.push(`- **[${r.id}]** ${r.toolName || r.title}: ${r.summary || "N/A"}`);
    if (r.error) lines.push(`  Error: ${r.error.slice(0, 100)}${r.error.length > 100 ? "..." : ""}`);
    if (firstFixLine) lines.push(`  Fix: ${firstFixLine}`);
    if (r.recurrenceCount > 1) lines.push(`  (已复现 ${r.recurrenceCount} 次)`);
  }
  lines.push("", "</past-learnings>");
  return lines.join("\n");
}

// ────────────────────────────────────────────────────────────────
// Auto-search: bootstrap recent learnings summary
// ────────────────────────────────────────────────────────────────

function buildRecentLearningsSummary(workspaceDir) {
  const sections = [];
  for (const file of LEARNINGS_FILES) {
    const filePath = path.join(workspaceDir, ".learnings", file);
    try {
      const { entries } = parseLearningsFile(filePath);
      const active = entries
        .filter((e) => e.id && e.status !== "archived")
        .sort((a, b) => {
          if (a.loggedDate && b.loggedDate) return b.loggedDate - a.loggedDate;
          return 0;
        })
        .slice(0, RECENT_ENTRIES_PER_FILE);
      if (active.length === 0) continue;
      const lines = [`### ${file} (最近 ${active.length} 条)`];
      for (const e of active) {
        const rc = e.recurrenceCount > 1 ? ` x${e.recurrenceCount}` : "";
        const date = e.logged ? e.logged.slice(0, 10) : "?";
        lines.push(`- [${e.id}] (${e.priority || "?"}${rc}) ${e.summary || e.title} [${e.status || "?"}, ${date}]`);
      }
      sections.push(lines.join("\n"));
    } catch { /* skip */ }
  }
  if (sections.length === 0) return null;
  return "## Recent Learnings (自动注入)\n\n" + sections.join("\n\n");
}

// ────────────────────────────────────────────────────────────────
// Auto-maintenance: dedup, archive, prune, promote
// ────────────────────────────────────────────────────────────────

function normalizeErrorPattern(entry) {
  const tool = (entry.toolName || entry.title || "unknown").toLowerCase().trim();
  let error = (entry.error || entry.summary || "").toLowerCase();
  // Normalize volatile parts
  error = error
    .replace(/\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}[:\d.]*/g, "<TS>")
    .replace(/\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/g, "<UUID>")
    .replace(/\b[0-9a-f]{8,}\b/g, "<HASH>")
    .replace(/sessions\/[\w-]+/g, "sessions/<SID>")
    .replace(/:\d+:\d+/g, ":<LINE>")
    .replace(/"\/[^"]*"/g, '"<PATH>"')
    .replace(/'\/[^']*'/g, "'<PATH>'")
    .replace(/\/(?:[\w.-]+\/){2,}[\w.-]*/g, "<PATH>")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 200);
  return crypto.createHash("sha256").update(tool + "|" + error).digest("hex").slice(0, 16);
}

function mergeDuplicates(entries) {
  if (entries.length > MAX_ENTRIES_FOR_MERGE) {
    debugLog("Skipping merge: too many entries", { count: entries.length });
    return { merged: entries, mergeCount: 0 };
  }
  const groups = new Map();
  for (const entry of entries) {
    if (!entry.id) { continue; }
    const pattern = normalizeErrorPattern(entry);
    if (!groups.has(pattern)) groups.set(pattern, []);
    groups.get(pattern).push(entry);
  }

  const result = [];
  let mergeCount = 0;
  const mergedIds = new Set();

  for (const [, group] of groups) {
    if (group.length === 1) {
      result.push(group[0]);
      continue;
    }
    // Sort newest first
    group.sort((a, b) => {
      if (a.loggedDate && b.loggedDate) return b.loggedDate - a.loggedDate;
      return 0;
    });
    const survivor = group[0];
    const totalRecurrence = group.reduce((sum, e) => sum + (e.recurrenceCount || 1), 0);
    const allDates = group.map((e) => e.loggedDate).filter(Boolean);
    const oldestDate = allDates.length > 0 ? new Date(Math.min(...allDates.map((d) => d.getTime()))) : null;
    const newestDate = allDates.length > 0 ? new Date(Math.max(...allDates.map((d) => d.getTime()))) : null;
    const mergedEntryIds = group.slice(1).map((e) => e.id).filter(Boolean);

    survivor.recurrenceCount = Math.max(totalRecurrence, group.length);
    if (oldestDate) survivor.firstSeen = oldestDate.toISOString().slice(0, 10);
    if (newestDate) survivor.lastSeen = newestDate.toISOString().slice(0, 10);

    // Add See Also references
    const metadata = survivor.sections.get("Metadata") || "";
    const seeAlso = mergedEntryIds.map((id) => id).join(", ");
    if (seeAlso) {
      const newMeta = metadata + `\n- See Also: ${seeAlso} (merged)`;
      survivor.sections.set("Metadata", newMeta);
    }
    survivor._modified = true;
    result.push(survivor);

    mergeCount += group.length - 1;
    for (const e of group.slice(1)) mergedIds.add(e.id);
  }

  // Add back entries without IDs (preserved verbatim)
  for (const entry of entries) {
    if (!entry.id) result.push(entry);
  }

  debugLog("Merge complete", { mergeCount, mergedIds: Array.from(mergedIds) });
  return { merged: result, mergeCount };
}

function archiveStale(entries, thresholdDays) {
  const cutoff = Date.now() - thresholdDays * 86400000;
  let archivedCount = 0;
  for (const entry of entries) {
    if (!entry.id || !entry.loggedDate) continue;
    if (entry.status === "pending" && entry.loggedDate.getTime() < cutoff) {
      entry.status = "archived";
      entry._modified = true;
      archivedCount++;
    }
  }
  return { entries, archivedCount };
}

function pruneOldArchives(entries, thresholdDays) {
  const cutoff = Date.now() - thresholdDays * 86400000;
  let prunedCount = 0;
  const kept = entries.filter((entry) => {
    if (entry.status === "archived" && entry.loggedDate && entry.loggedDate.getTime() < cutoff) {
      prunedCount++;
      return false;
    }
    return true;
  });
  return { entries: kept, prunedCount };
}

function identifyPromotionCandidates(entries) {
  return entries.filter(
    (e) => e.id && e.recurrenceCount >= PROMOTION_RECURRENCE_THRESHOLD && e.status === "pending"
  );
}

function appendPromotionSection(preamble, candidates) {
  if (candidates.length === 0) return preamble;
  const lines = [
    "",
    "## Promotion Candidates",
    "",
    "以下条目复现 >= 3 次，建议 promote 到 SOUL.md / TOOLS.md / AGENTS.md：",
    "",
  ];
  for (const c of candidates) {
    lines.push(`- **[${c.id}]** (复现: ${c.recurrenceCount}) ${c.summary || c.title}`);
  }
  lines.push("");

  // Replace existing section or append
  const marker = "## Promotion Candidates";
  const idx = preamble.indexOf(marker);
  if (idx >= 0) {
    // Find the end of this section (next ## or end of preamble)
    const rest = preamble.slice(idx + marker.length);
    const nextH2 = rest.search(/\n## /);
    if (nextH2 >= 0) {
      return preamble.slice(0, idx) + lines.join("\n") + rest.slice(nextH2);
    }
    return preamble.slice(0, idx) + lines.join("\n");
  }
  return preamble.trimEnd() + "\n" + lines.join("\n");
}

function createBackup(learningsDir) {
  const backupDir = path.join(learningsDir, ".backup");
  fs.mkdirSync(backupDir, { recursive: true });
  const timestamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
  const thisBackup = path.join(backupDir, timestamp);
  fs.mkdirSync(thisBackup, { recursive: true });
  for (const file of LEARNINGS_FILES) {
    const src = path.join(learningsDir, file);
    if (fs.existsSync(src)) {
      fs.copyFileSync(src, path.join(thisBackup, file));
    }
  }
  // Clean old backups, keep MAX_BACKUPS
  try {
    const dirs = fs.readdirSync(backupDir)
      .filter((d) => fs.statSync(path.join(backupDir, d)).isDirectory())
      .sort()
      .reverse();
    for (const old of dirs.slice(MAX_BACKUPS)) {
      fs.rmSync(path.join(backupDir, old), { recursive: true, force: true });
    }
  } catch { /* ignore cleanup errors */ }
  return thisBackup;
}

function runMaintenance(workspaceDir, state, stateFile) {
  // Check interval
  if (state.lastMaintenanceRun) {
    const lastRun = new Date(state.lastMaintenanceRun).getTime();
    if (!isNaN(lastRun) && Date.now() - lastRun < MAINTENANCE_INTERVAL_MS) {
      debugLog("Skipping maintenance: last run too recent", { lastRun: state.lastMaintenanceRun });
      return;
    }
  }

  const learningsDir = path.join(workspaceDir, ".learnings");
  if (!fs.existsSync(learningsDir)) return;

  // Backup before maintenance
  try {
    createBackup(learningsDir);
  } catch (err) {
    debugLog("Backup failed, aborting maintenance", { error: err.message });
    return;
  }

  const stats = { merged: 0, archived: 0, pruned: 0, promoted: 0 };

  for (const file of LEARNINGS_FILES) {
    const filePath = path.join(learningsDir, file);
    if (!fs.existsSync(filePath)) continue;

    try {
      let { preamble, entries } = parseLearningsFile(filePath);
      if (entries.length === 0) continue;

      // Merge duplicates (only ERRORS.md)
      if (file === "ERRORS.md") {
        const mergeResult = mergeDuplicates(entries);
        entries = mergeResult.merged;
        stats.merged += mergeResult.mergeCount;
      }

      // Archive stale
      const archiveResult = archiveStale(entries, STALE_THRESHOLD_DAYS);
      entries = archiveResult.entries;
      stats.archived += archiveResult.archivedCount;

      // Prune old archives
      const pruneResult = pruneOldArchives(entries, PRUNE_THRESHOLD_DAYS);
      entries = pruneResult.entries;
      stats.pruned += pruneResult.prunedCount;

      // Promotion candidates (only ERRORS.md)
      if (file === "ERRORS.md") {
        const candidates = identifyPromotionCandidates(entries);
        if (candidates.length > 0) {
          preamble = appendPromotionSection(preamble, candidates);
          stats.promoted += candidates.length;
        }
      }

      // Write back if anything changed
      const anyModified = entries.some((e) => e._modified) || stats.merged > 0 || stats.pruned > 0;
      if (anyModified || stats.promoted > 0) {
        const content = serializeEntries(preamble, entries);
        atomicWriteFile(filePath, content);
      }
    } catch (err) {
      debugLog("Maintenance error on file", { file, error: err.message });
    }
  }

  // Update state
  state.lastMaintenanceRun = toBeijingTime(new Date());
  state.maintenanceStats = {
    lastMerged: stats.merged,
    lastArchived: stats.archived,
    lastPruned: stats.pruned,
    lastPromoted: stats.promoted,
    totalRuns: (state.maintenanceStats?.totalRuns || 0) + 1,
  };
  saveState(stateFile, state);
  debugLog("Maintenance complete", stats);
}

// ────────────────────────────────────────────────────────────────
// Transcript error scanning (existing, enhanced with recurrence)
// ────────────────────────────────────────────────────────────────

function extractTextContent(content) {
  if (!Array.isArray(content)) {
    return "";
  }
  return content
    .filter((item) => item && typeof item === "object" && item.type === "text" && typeof item.text === "string")
    .map((item) => item.text)
    .join("\n");
}

function parseToolErrorMessage(message) {
  const text = extractTextContent(message.content);
  const trimmed = text.trim();

  const fromDetails =
    (message.details && typeof message.details.error === "string" && message.details.error) ||
    (message.details &&
      message.details.status === "error" &&
      typeof message.details.aggregated === "string" &&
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
    if (parsed && typeof parsed === "object") {
      if (typeof parsed.error === "string" && parsed.error.trim()) {
        return parsed.error.trim();
      }
      if (typeof parsed.message === "string" && parsed.message.trim()) {
        return parsed.message.trim();
      }
    }
  } catch {
    // Ignore JSON parse failures.
  }

  return trimmed;
}

function isToolErrorMessage(message) {
  if (!message || message.role !== "toolResult") {
    return false;
  }

  if (message.details && message.details.status === "error") {
    return true;
  }

  const text = extractTextContent(message.content);
  if (!text) {
    return false;
  }

  if (message.isError === true) {
    return true;
  }

  if (text.includes("Validation failed for tool")) {
    return true;
  }

  try {
    const parsed = JSON.parse(text);
    return parsed && typeof parsed === "object" && parsed.status === "error";
  } catch {
    return text.includes("ENOENT") || text.includes("Error:") || text.startsWith("Validation failed for tool");
  }
}

function buildToolCallMap(entries) {
  const map = new Map();
  for (const entry of entries) {
    if (entry?.type !== "message" || entry?.message?.role !== "assistant") {
      continue;
    }
    const content = Array.isArray(entry.message.content) ? entry.message.content : [];
    for (const block of content) {
      if (!block || typeof block !== "object" || block.type !== "toolCall" || typeof block.id !== "string") {
        continue;
      }
      map.set(block.id, {
        toolName: typeof block.name === "string" ? block.name : "unknown",
        params: block.arguments ?? {},
      });
    }
  }
  return map;
}

function extractTranscriptErrors(sessionKey, sessionFile) {
  const stats = fs.statSync(sessionFile);
  if (stats.size > MAX_TRANSCRIPT_BYTES) {
    debugLog("Skipping transcript scan: file too large", { sessionKey, sessionFile, size: stats.size });
    return [];
  }

  const lines = fs
    .readFileSync(sessionFile, "utf8")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const entries = lines.map((line) => {
    try {
      return JSON.parse(line);
    } catch {
      return null;
    }
  }).filter(Boolean);

  const toolCalls = buildToolCallMap(entries);
  const errors = [];

  for (const entry of entries) {
    if (entry.type !== "message" || !isToolErrorMessage(entry.message)) {
      continue;
    }

    const message = entry.message;
    const toolCall = toolCalls.get(message.toolCallId);
    const toolName = message.toolName || toolCall?.toolName || "unknown";
    const params = toolCall?.params || {};
    const errorMessage = parseToolErrorMessage(message);
    if (!errorMessage) {
      continue;
    }

    const signature = crypto
      .createHash("sha256")
      .update([sessionKey, message.toolCallId || "", toolName, errorMessage].join("|"))
      .digest("hex")
      .slice(0, 16);

    errors.push({
      signature,
      sessionKey,
      toolName,
      toolCallId: message.toolCallId || null,
      params,
      errorMessage,
      timestamp: message.timestamp || entry.timestamp || toBeijingTime(new Date()),
    });
  }

  return errors;
}

function ensureLearningsFiles(workspaceDir) {
  const learningsDir = path.join(workspaceDir, ".learnings");
  const errorsFile = path.join(learningsDir, "ERRORS.md");
  const stateFile = path.join(learningsDir, ".self-improvement-state.json");
  if (!fs.existsSync(learningsDir)) {
    fs.mkdirSync(learningsDir, { recursive: true });
  }
  if (!fs.existsSync(errorsFile)) {
    fs.writeFileSync(
      errorsFile,
      "# ERRORS.md - 错误记录\n\n记录命令失败和异常。\n\n## 错误记录\n\n",
      "utf8"
    );
  }
  return { learningsDir, errorsFile, stateFile };
}

function loadState(stateFile) {
  const parsed = safeReadJson(stateFile);
  if (parsed && Array.isArray(parsed.processedSignatures)) {
    parsed.lastMaintenanceRun = parsed.lastMaintenanceRun || null;
    parsed.maintenanceStats = parsed.maintenanceStats || {
      lastMerged: 0, lastArchived: 0, lastPruned: 0, lastPromoted: 0, totalRuns: 0,
    };
    return parsed;
  }
  return {
    processedSignatures: [],
    lastMaintenanceRun: null,
    maintenanceStats: { lastMerged: 0, lastArchived: 0, lastPruned: 0, lastPromoted: 0, totalRuns: 0 },
  };
}

function saveState(stateFile, state) {
  fs.writeFileSync(stateFile, JSON.stringify(state, null, 2), "utf8");
}

/**
 * Append a new error or update recurrence of an existing one.
 */
function appendOrUpdateErrorEntry(errorsFile, item, workspaceDir) {
  const today = new Date().toISOString().slice(0, 10);

  // Build a pseudo-entry to compute pattern
  const pseudo = {
    toolName: item.toolName,
    title: item.toolName,
    error: item.errorMessage,
    summary: `Tool execution failed: ${item.toolName}`,
  };
  const pattern = normalizeErrorPattern(pseudo);

  // Check existing entries for the same pattern
  try {
    const { preamble, entries } = parseLearningsFile(errorsFile);
    for (const entry of entries) {
      if (!entry.id) continue;
      const existingPattern = normalizeErrorPattern(entry);
      if (existingPattern === pattern) {
        // Update recurrence
        entry.recurrenceCount = (entry.recurrenceCount || 1) + 1;
        entry.lastSeen = today;
        if (!entry.firstSeen) entry.firstSeen = entry.logged ? entry.logged.slice(0, 10) : today;
        entry._modified = true;
        const content = serializeEntries(preamble, entries);
        atomicWriteFile(errorsFile, content);
        debugLog("Updated recurrence for existing error", {
          id: entry.id,
          recurrenceCount: entry.recurrenceCount,
          pattern,
        });
        return "updated";
      }
    }
  } catch (err) {
    debugLog("Failed to check recurrence, appending as new", { error: err.message });
  }

  // No match found: append new entry
  const entry = `
## [${generateErrorId()}] ${item.toolName}

**Logged**: ${toBeijingTime(new Date(item.timestamp))}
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
- Tool Call ID: ${item.toolCallId || "unknown"}

### Suggested Fix
Investigate the error cause and verify parameters

### Metadata
- Reproducible: unknown
- Auto-detected: true
- Signature: ${item.signature}
- Recurrence-Count: 1
- First-Seen: ${today}
- Last-Seen: ${today}

---
`;
  fs.appendFileSync(errorsFile, entry, "utf8");
  return "appended";
}

function scanAndLogTranscriptErrors(sessionKey) {
  const workspaceDir = resolveWorkspaceDir(sessionKey);
  const sessionFile = resolveSessionFile(sessionKey);
  if (!sessionFile) {
    debugLog("No session file found for transcript scan", { sessionKey });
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
    appendOrUpdateErrorEntry(errorsFile, item, workspaceDir);
    processed.add(item.signature);
    logged += 1;
  }

  state.processedSignatures = Array.from(processed).slice(-MAX_PROCESSED_SIGNATURES);
  saveState(stateFile, state);
  debugLog("Transcript scan complete", {
    sessionKey,
    sessionFile,
    scanned: transcriptErrors.length,
    logged,
  });

  return { scanned: transcriptErrors.length, logged };
}

// ────────────────────────────────────────────────────────────────
// Main handler
// ────────────────────────────────────────────────────────────────

const handler = async (event) => {
  if (!event || typeof event !== "object") {
    return;
  }

  debugLog("Hook handler called", { type: event.type, action: event.action, sessionKey: event.sessionKey });

  // ── agent:bootstrap ──
  if (event.type === "agent" && event.action === "bootstrap") {
    if (!event.context || typeof event.context !== "object") {
      return;
    }

    const sessionKey = event.sessionKey || "";
    if (sessionKey.includes(":subagent:")) {
      return;
    }

    // 1. Inject reminder (existing)
    if (Array.isArray(event.context.bootstrapFiles)) {
      const alreadyInjected = event.context.bootstrapFiles.some((file) => {
        return file && typeof file === "object" && file.path === "SELF_IMPROVEMENT_REMINDER.md";
      });
      if (!alreadyInjected) {
        event.context.bootstrapFiles.push({
          path: "SELF_IMPROVEMENT_REMINDER.md",
          content: REMINDER_CONTENT,
          virtual: true,
        });
      }
    }

    // 2. Scan transcript errors (enhanced with recurrence tracking)
    scanAndLogTranscriptErrors(sessionKey);

    // 3. Inject recent learnings summary
    try {
      const workspaceDir = resolveWorkspaceDir(sessionKey);
      const summary = buildRecentLearningsSummary(workspaceDir);
      if (summary && Array.isArray(event.context.bootstrapFiles)) {
        const alreadyHas = event.context.bootstrapFiles.some(
          (f) => f && f.path === "RECENT_LEARNINGS.md"
        );
        if (!alreadyHas) {
          event.context.bootstrapFiles.push({
            path: "RECENT_LEARNINGS.md",
            content: summary,
            virtual: true,
          });
          debugLog("Injected recent learnings summary into bootstrap");
        }
      }
    } catch (err) {
      debugLog("Failed to inject recent learnings", { error: err.message });
    }

    return;
  }

  // ── message:preprocessed ──
  if (event.type === "message" && event.action === "preprocessed") {
    const sessionKey = event.sessionKey || "";

    // Skip subagents for transcript scan
    if (!sessionKey.includes(":subagent:")) {
      scanAndLogTranscriptErrors(sessionKey);
    }

    // Auto-search past learnings based on message content
    try {
      const userText = event.context?.body || event.context?.bodyForAgent || "";
      if (typeof userText === "string" && userText.length > 5) {
        const keywords = extractKeywords(userText);
        if (keywords.length > 0) {
          const workspaceDir = resolveWorkspaceDir(sessionKey);
          const results = searchAllEntries(workspaceDir, keywords);
          const formatted = formatSearchResults(results);
          if (formatted) {
            if (Array.isArray(event.messages)) {
              event.messages.push(formatted);
            } else if (event.context && typeof event.context.bodyForAgent === "string") {
              event.context.bodyForAgent = formatted + "\n\n" + event.context.bodyForAgent;
            }
            debugLog("Injected past learnings into message context", {
              keywords: keywords.slice(0, 5),
              matchCount: results.length,
              ids: results.map((e) => e.id),
            });
          }
        }
      }
    } catch (err) {
      debugLog("Failed to search past learnings", { error: err.message });
    }
  }
};

module.exports = handler;
module.exports.default = handler;
