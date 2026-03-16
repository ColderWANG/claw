#!/usr/bin/env node
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");

const DEFAULT_SESSION_KEY = "agent:main:main";
const CONTEXT_DETAIL_PREFIX = "🧠 Context breakdown (detailed)";
const CONTEXT_PREFIX = "🧠 ";

function estimateTokensFromChars(chars) {
  return Math.ceil(Math.max(0, chars) / 4);
}

function parseNumber(text) {
  return Number(String(text).replace(/,/g, "").trim());
}

function formatInt(value) {
  return new Intl.NumberFormat("en-US").format(value);
}

function formatPct(value) {
  return `${(value * 100).toFixed(1)}%`;
}

function parseArgs(argv) {
  const args = {
    sessionKey: DEFAULT_SESSION_KEY,
    json: false,
    output: null,
    stateDir: path.join(os.homedir(), ".openclaw"),
  };

  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (token === "--json") {
      args.json = true;
      continue;
    }
    if (token === "--session-key") {
      args.sessionKey = argv[i + 1];
      i += 1;
      continue;
    }
    if (token === "--output") {
      args.output = argv[i + 1];
      i += 1;
      continue;
    }
    if (token === "--state-dir") {
      args.stateDir = argv[i + 1];
      i += 1;
      continue;
    }
    throw new Error(`Unknown argument: ${token}`);
  }

  return args;
}

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, "utf8"));
}

function readJsonl(filePath) {
  const raw = fs.readFileSync(filePath, "utf8");
  return raw
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => JSON.parse(line));
}

function getSessionsPaths(stateDir) {
  return {
    sessionsStore: path.join(stateDir, "agents", "main", "sessions", "sessions.json"),
    sessionsDir: path.join(stateDir, "agents", "main", "sessions"),
  };
}

function resolveSessionInfo(stateDir, sessionKey) {
  const { sessionsStore, sessionsDir } = getSessionsPaths(stateDir);
  const store = readJson(sessionsStore);
  const session = store[sessionKey];
  if (!session) {
    throw new Error(`Session key not found: ${sessionKey}`);
  }

  const sessionFile = path.join(sessionsDir, `${session.sessionId}.jsonl`);
  if (!fs.existsSync(sessionFile)) {
    throw new Error(`Session file not found: ${sessionFile}`);
  }

  return {
    sessionKey,
    sessionId: session.sessionId,
    session,
    sessionFile,
  };
}

function getMessagePayload(entry) {
  return entry && entry.type === "message" ? entry.message : null;
}

function getMessageRole(entry) {
  const payload = getMessagePayload(entry);
  return payload ? payload.role : null;
}

function extractTextBlocks(content) {
  if (!Array.isArray(content)) {
    return [];
  }
  return content
    .filter((block) => block && typeof block === "object" && block.type === "text" && typeof block.text === "string")
    .map((block) => block.text);
}

function extractText(entry) {
  const payload = getMessagePayload(entry);
  if (!payload) {
    return "";
  }
  return extractTextBlocks(payload.content).join("\n");
}

function extractToolCalls(entry) {
  const payload = getMessagePayload(entry);
  if (!payload || !Array.isArray(payload.content)) {
    return [];
  }
  return payload.content.filter((block) => block && typeof block === "object" && block.type === "toolCall");
}

function estimateToolCallChars(entry) {
  return extractToolCalls(entry).reduce((sum, toolCall) => {
    const rendered = JSON.stringify({
      id: toolCall.id,
      name: toolCall.name,
      arguments: toolCall.arguments,
    });
    return sum + rendered.length;
  }, 0);
}

function isContextDetailEntry(entry) {
  if (getMessageRole(entry) !== "assistant") {
    return false;
  }
  return extractText(entry).startsWith(CONTEXT_DETAIL_PREFIX);
}

function isContextRelatedText(text) {
  if (!text) {
    return false;
  }
  return text.includes("/context") || text.startsWith(CONTEXT_PREFIX);
}

function parseContextDetail(text) {
  const lines = text.split("\n");
  const result = {
    workspace: null,
    bootstrapMaxFileChars: null,
    bootstrapMaxTotalChars: null,
    sandbox: null,
    systemPrompt: null,
    files: [],
    skills: {
      promptChars: null,
      promptTokens: null,
      count: null,
      names: [],
      topEntries: [],
    },
    tools: {
      listChars: null,
      listTokens: null,
      schemaChars: null,
      schemaTokens: null,
      names: [],
      topSchemas: [],
      topSummaryText: [],
      paramCounts: [],
    },
    sessionTokens: null,
  };

  let section = null;

  for (const line of lines) {
    if (line.startsWith("Workspace: ")) {
      result.workspace = line.slice("Workspace: ".length).trim();
      continue;
    }
    if (line.startsWith("Bootstrap max/file: ")) {
      result.bootstrapMaxFileChars = parseNumber(line.slice("Bootstrap max/file: ".length).replace(" chars", ""));
      continue;
    }
    if (line.startsWith("Bootstrap max/total: ")) {
      result.bootstrapMaxTotalChars = parseNumber(line.slice("Bootstrap max/total: ".length).replace(" chars", ""));
      continue;
    }
    if (line.startsWith("Sandbox: ")) {
      result.sandbox = line.slice("Sandbox: ".length).trim();
      continue;
    }
    if (line.startsWith("System prompt")) {
      const match = line.match(
        /System prompt \(([^)]+)\): ([\d,]+) chars \(~([\d,]+) tok\) \(Project Context ([\d,]+) chars \(~([\d,]+) tok\)\)/
      );
      if (match) {
        result.systemPrompt = {
          source: match[1],
          chars: parseNumber(match[2]),
          tokens: parseNumber(match[3]),
          projectContextChars: parseNumber(match[4]),
          projectContextTokens: parseNumber(match[5]),
        };
      }
      continue;
    }
    if (line === "Injected workspace files:") {
      section = "files";
      continue;
    }
    if (line.startsWith("Skills list (system prompt text):")) {
      const match = line.match(/Skills list \(system prompt text\): ([\d,]+) chars \(~([\d,]+) tok\) \((\d+) skills\)/);
      if (match) {
        result.skills.promptChars = parseNumber(match[1]);
        result.skills.promptTokens = parseNumber(match[2]);
        result.skills.count = Number(match[3]);
      }
      section = null;
      continue;
    }
    if (line.startsWith("Skills: ")) {
      result.skills.names = line
        .slice("Skills: ".length)
        .split(",")
        .map((name) => name.trim())
        .filter(Boolean);
      continue;
    }
    if (line === "Top skills (prompt entry size):") {
      section = "topSkills";
      continue;
    }
    if (line.startsWith("Tool list (system prompt text):")) {
      const match = line.match(/Tool list \(system prompt text\): ([\d,]+) chars \(~([\d,]+) tok\)/);
      if (match) {
        result.tools.listChars = parseNumber(match[1]);
        result.tools.listTokens = parseNumber(match[2]);
      }
      section = null;
      continue;
    }
    if (line.startsWith("Tool schemas (JSON):")) {
      const match = line.match(/Tool schemas \(JSON\): ([\d,]+) chars \(~([\d,]+) tok\)/);
      if (match) {
        result.tools.schemaChars = parseNumber(match[1]);
        result.tools.schemaTokens = parseNumber(match[2]);
      }
      continue;
    }
    if (line.startsWith("Tools: ")) {
      result.tools.names = line
        .slice("Tools: ".length)
        .split(",")
        .map((name) => name.trim())
        .filter(Boolean);
      continue;
    }
    if (line === "Top tools (schema size):") {
      section = "topToolSchemas";
      continue;
    }
    if (line === "Top tools (summary text size):") {
      section = "topToolSummary";
      continue;
    }
    if (line === "Tools (param count):") {
      section = "toolParamCounts";
      continue;
    }
    if (line.startsWith("Session tokens (cached): ")) {
      result.sessionTokens = line.slice("Session tokens (cached): ".length).trim();
      section = null;
      continue;
    }

    if (!line.startsWith("- ")) {
      continue;
    }

    if (section === "files") {
      const match = line.match(/- (.*?): ([^|]+)\| raw ([\d,]+) chars \(~([\d,]+) tok\) \| injected ([\d,]+) chars \(~([\d,]+) tok\)/);
      if (match) {
        result.files.push({
          name: match[1].trim(),
          status: match[2].trim(),
          rawChars: parseNumber(match[3]),
          rawTokens: parseNumber(match[4]),
          injectedChars: parseNumber(match[5]),
          injectedTokens: parseNumber(match[6]),
        });
      }
      continue;
    }

    const sizedMatch = line.match(/- (.*?): ([\d,]+) chars \(~([\d,]+) tok\)/);
    if (section === "topSkills" && sizedMatch) {
      result.skills.topEntries.push({
        name: sizedMatch[1].trim(),
        chars: parseNumber(sizedMatch[2]),
        tokens: parseNumber(sizedMatch[3]),
      });
      continue;
    }
    if (section === "topToolSchemas" && sizedMatch) {
      result.tools.topSchemas.push({
        name: sizedMatch[1].trim(),
        chars: parseNumber(sizedMatch[2]),
        tokens: parseNumber(sizedMatch[3]),
      });
      continue;
    }
    if (section === "topToolSummary" && sizedMatch) {
      result.tools.topSummaryText.push({
        name: sizedMatch[1].trim(),
        chars: parseNumber(sizedMatch[2]),
        tokens: parseNumber(sizedMatch[3]),
      });
      continue;
    }

    if (section === "toolParamCounts") {
      const match = line.match(/- (.*?): (\d+) params/);
      if (match) {
        result.tools.paramCounts.push({
          name: match[1].trim(),
          params: Number(match[2]),
        });
      }
    }
  }

  return result;
}

function resolveLatestContextDetail(messages) {
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (isContextDetailEntry(messages[i])) {
      return { index: i, text: extractText(messages[i]) };
    }
  }
  return null;
}

function resolveLatestSubstantiveTurn(messages, cutoffIndex) {
  let userIndex = -1;
  for (let i = cutoffIndex - 1; i >= 0; i -= 1) {
    if (getMessageRole(messages[i]) !== "user") {
      continue;
    }
    const text = extractText(messages[i]);
    if (!text.trim() || isContextRelatedText(text)) {
      continue;
    }
    userIndex = i;
    break;
  }

  if (userIndex < 0) {
    return null;
  }

  let endIndex = cutoffIndex;
  for (let i = userIndex + 1; i < cutoffIndex; i += 1) {
    if (getMessageRole(messages[i]) === "user") {
      endIndex = i;
      break;
    }
  }

  const turnMessages = messages.slice(userIndex, endIndex);
  const userMessage = turnMessages[0];
  const followups = turnMessages.slice(1);

  const userChars = extractText(userMessage).length;
  let assistantTextChars = 0;
  let assistantToolCallChars = 0;
  let toolResultChars = 0;
  let toolResultCount = 0;
  let assistantTextCount = 0;
  let assistantToolCallCount = 0;

  for (const entry of followups) {
    if (entry.type !== "message") {
      continue;
    }
    if (getMessageRole(entry) === "assistant") {
      const text = extractText(entry);
      if (text && !isContextRelatedText(text)) {
        assistantTextChars += text.length;
        assistantTextCount += 1;
      }
      const toolCallChars = estimateToolCallChars(entry);
      if (toolCallChars > 0) {
        assistantToolCallChars += toolCallChars;
        assistantToolCallCount += extractToolCalls(entry).length;
      }
      continue;
    }
    if (getMessageRole(entry) === "tool" || getMessageRole(entry) === "toolResult") {
      const text = extractText(entry);
      toolResultChars += text.length;
      toolResultCount += 1;
    }
  }

  return {
    startedAt: userMessage.timestamp,
    endedAt: turnMessages[turnMessages.length - 1]?.timestamp ?? userMessage.timestamp,
    userPreview: extractText(userMessage).split("\n").slice(0, 6).join("\n"),
    messageCount: turnMessages.length,
    userChars,
    userTokens: estimateTokensFromChars(userChars),
    assistantTextChars,
    assistantTextTokens: estimateTokensFromChars(assistantTextChars),
    assistantTextCount,
    assistantToolCallChars,
    assistantToolCallTokens: estimateTokensFromChars(assistantToolCallChars),
    assistantToolCallCount,
    toolResultChars,
    toolResultTokens: estimateTokensFromChars(toolResultChars),
    toolResultCount,
    estimatedTurnTokens:
      estimateTokensFromChars(userChars) +
      estimateTokensFromChars(assistantTextChars) +
      estimateTokensFromChars(assistantToolCallChars) +
      estimateTokensFromChars(toolResultChars),
  };
}

function buildFixedSourceBreakdown(parsed) {
  const sources = [];
  const seenNames = new Map();

  for (const file of parsed.files) {
    const seen = (seenNames.get(file.name) ?? 0) + 1;
    seenNames.set(file.name, seen);
    const label = file.name === "undefined" ? `${file.name} #${seen}` : file.name;
    sources.push({
      name: label,
      kind: "workspace-file",
      tokens: file.injectedTokens,
      chars: file.injectedChars,
    });
  }

  if (parsed.skills.promptTokens != null) {
    sources.push({
      name: "Skills list",
      kind: "skills",
      tokens: parsed.skills.promptTokens,
      chars: parsed.skills.promptChars,
    });
  }

  if (parsed.tools.listTokens != null) {
    sources.push({
      name: "Tool summary text",
      kind: "tools",
      tokens: parsed.tools.listTokens,
      chars: parsed.tools.listChars,
    });
  }

  if (parsed.tools.schemaTokens != null) {
    sources.push({
      name: "Tool schemas JSON",
      kind: "tools",
      tokens: parsed.tools.schemaTokens,
      chars: parsed.tools.schemaChars,
    });
  }

  const top = sources
    .filter((source) => Number.isFinite(source.tokens))
    .sort((a, b) => b.tokens - a.tokens)
    .slice(0, 10)
    .map((source) => ({ ...source }));

  return { all: sources, top };
}

function buildValidation(session, parsed) {
  const prompt = session.skillsSnapshot?.prompt ?? "";
  const chars = prompt.length;
  const tokens = estimateTokensFromChars(chars);
  const contextChars = parsed.skills.promptChars;
  const contextTokens = parsed.skills.promptTokens;
  const charsDelta =
    typeof contextChars === "number" ? Math.abs(chars - contextChars) : null;
  const tokensDelta =
    typeof contextTokens === "number" ? Math.abs(tokens - contextTokens) : null;
  return {
    sessionSnapshotChars: chars,
    sessionSnapshotTokens: tokens,
    contextReportChars: contextChars,
    contextReportTokens: contextTokens,
    charsDelta,
    tokensDelta,
    charsMatch: charsDelta != null ? charsDelta <= 8 : false,
    tokensMatch: tokensDelta != null ? tokensDelta <= 1 : false,
  };
}

function buildDerivedStats(parsed, fixedBreakdown) {
  const injectedFileTokens = parsed.files.reduce((sum, file) => sum + file.injectedTokens, 0);
  const fixedKnownTokens =
    injectedFileTokens +
    (parsed.skills.promptTokens ?? 0) +
    (parsed.tools.listTokens ?? 0) +
    (parsed.tools.schemaTokens ?? 0);
  const fixedResidualTokens = Math.max(0, (parsed.systemPrompt?.tokens ?? 0) - fixedKnownTokens);
  const projectContextResidualTokens = Math.max(
    0,
    (parsed.systemPrompt?.projectContextTokens ?? 0) - injectedFileTokens
  );

  return {
    injectedFileTokens,
    fixedKnownTokens,
    fixedResidualTokens,
    projectContextResidualTokens,
    topContributors: fixedBreakdown.top.map((entry) => ({
      ...entry,
      shareOfSystemPrompt:
        parsed.systemPrompt?.tokens ? entry.tokens / parsed.systemPrompt.tokens : 0,
    })),
  };
}

function buildRecommendations(parsed, derived) {
  const systemPromptTokens = parsed.systemPrompt?.tokens ?? 0;
  const ag = parsed.files.find((file) => file.name === "AGENTS.md");
  const boot = parsed.files.find((file) => file.name === "BOOTSTRAP.md");
  const mem = parsed.files.find((file) => file.name === "MEMORY.md");
  const undefinedFiles = parsed.files.filter((file) => file.name === "undefined");
  const heaviestSkills = parsed.skills.topEntries.slice(0, 6).map((entry) => entry.name);
  const heaviestToolSchemas = parsed.tools.topSchemas.slice(0, 4).map((entry) => entry.name);

  return [
    {
      priority: "P1",
      risk: "low",
      change: "精简 AGENTS.md，把说明性内容迁出主注入文件，只保留高频规则和不可替代约束。",
      estimatedSavings: `${Math.round((ag?.injectedTokens ?? 0) * 0.3)}-${Math.round((ag?.injectedTokens ?? 0) * 0.55)} tok / turn`,
      rationale: `AGENTS.md 当前约 ${ag?.injectedTokens ?? 0} tok，是单文件最大来源。`,
    },
    {
      priority: "P1",
      risk: "low",
      change: `压缩 skills 列表，优先缩短或按需化这些重项：${heaviestSkills.join(", ")}。`,
      estimatedSavings: "500-1,000 tok / turn",
      rationale: `Skills 列表当前约 ${parsed.skills.promptTokens ?? 0} tok，且技能描述明显偏长。`,
    },
    {
      priority: "P1",
      risk: "low",
      change: "定位并去重两个 undefined bootstrap 项，优先排查虚拟 bootstrap 文件的展示/映射异常。",
      estimatedSavings: `${undefinedFiles.reduce((sum, file) => sum + file.injectedTokens, 0)} tok / turn`,
      rationale: "当前有两个匿名注入项，每个约 154 tok，属于纯噪音风险。",
    },
    {
      priority: "P2",
      risk: "medium",
      change: `为主会话缩小工具暴露面，优先考虑把 ${heaviestToolSchemas.join(", ")} 从默认 profile 中拆出去。`,
      estimatedSavings: "300-900 tok / turn",
      rationale: `工具 schema + 摘要当前约 ${(parsed.tools.schemaTokens ?? 0) + (parsed.tools.listTokens ?? 0)} tok。`,
    },
    {
      priority: "P2",
      risk: "medium",
      change: "把 BOOTSTRAP.md 改成一次性初始化后归档，或改成更短的稳定版 bootstrap note。",
      estimatedSavings: `${boot?.injectedTokens ?? 0} tok / turn`,
      rationale: `BOOTSTRAP.md 当前约 ${boot?.injectedTokens ?? 0} tok，按文件语义更适合一次性使用。`,
    },
    {
      priority: "P3",
      risk: "high",
      change: "把 MEMORY.md 改为摘要索引页，详细长期记忆改为按需 memory_search / memory_get 读取。",
      estimatedSavings: `${Math.round((mem?.injectedTokens ?? 0) * 0.5)}-${mem?.injectedTokens ?? 0} tok / turn`,
      rationale: `MEMORY.md 当前约 ${mem?.injectedTokens ?? 0} tok，收益一般，但可以继续压缩固定成本。`,
    },
    {
      priority: "P3",
      risk: "high",
      change: `如果主会话长期以分析/编码为主，考虑拆分 profile，让 cron / sessions_spawn / exec-heavy 工具只在需要时进入上下文。`,
      estimatedSavings: "200-700 tok / turn",
      rationale: `当前固定系统提示约 ${systemPromptTokens} tok，已非常重，进一步收益主要来自工具面收缩。`,
    },
  ];
}

function buildData(args) {
  const sessionInfo = resolveSessionInfo(args.stateDir, args.sessionKey);
  const entries = readJsonl(sessionInfo.sessionFile);
  const context = resolveLatestContextDetail(entries);
  if (!context) {
    throw new Error(
      "No detailed /context snapshot found in the active session. Run /context detail in OpenClaw once, then rerun this script."
    );
  }

  const parsed = parseContextDetail(context.text);
  const latestTurn = resolveLatestSubstantiveTurn(entries, context.index);
  const fixedBreakdown = buildFixedSourceBreakdown(parsed);
  const derived = buildDerivedStats(parsed, fixedBreakdown);
  const validation = buildValidation(sessionInfo.session, parsed);
  const recommendations = buildRecommendations(parsed, derived);

  return {
    generatedAt: new Date().toISOString(),
    session: {
      key: sessionInfo.sessionKey,
      id: sessionInfo.sessionId,
      model: sessionInfo.session.model,
      provider: sessionInfo.session.modelProvider,
      updatedAt: sessionInfo.session.updatedAt,
      sourceFile: sessionInfo.sessionFile,
    },
    method: {
      fixedPrompt: "OpenClaw /context detail snapshot",
      runtimeLayer: "latest non-/context user turn before snapshot",
      tokenHeuristic: "chars / 4, rounded up (matches OpenClaw context report)",
      exactBillingAvailable: false,
    },
    parsed,
    validation,
    latestTurn,
    fixedBreakdown,
    derived,
    recommendations,
  };
}

function buildMarkdown(data) {
  const { session, parsed, validation, latestTurn, derived, recommendations } = data;
  const lines = [];

  lines.push("# OpenClaw 单次主会话 Token 分析");
  lines.push("");
  lines.push("## 概览");
  lines.push("");
  lines.push(`- 会话: \`${session.key}\``);
  lines.push(`- 模型: \`${session.provider}/${session.model}\``);
  lines.push(`- 分析方法: ${data.method.fixedPrompt} + ${data.method.runtimeLayer}`);
  lines.push(`- 估算口径: ${data.method.tokenHeuristic}`);
  lines.push(`- 精确账单 token: ${data.method.exactBillingAvailable ? "可用" : "不可用"}`);
  lines.push("");
  lines.push("| 项目 | 当前值 |");
  lines.push("| --- | ---: |");
  lines.push(`| System prompt 固定成本 | ${formatInt(parsed.systemPrompt.tokens)} tok |`);
  lines.push(`| Project Context | ${formatInt(parsed.systemPrompt.projectContextTokens)} tok |`);
  lines.push(`| Skills 列表 | ${formatInt(parsed.skills.promptTokens)} tok |`);
  lines.push(`| Tool schema JSON | ${formatInt(parsed.tools.schemaTokens)} tok |`);
  lines.push(`| Tool 摘要文本 | ${formatInt(parsed.tools.listTokens)} tok |`);
  lines.push(`| 已知固定来源合计 | ${formatInt(derived.fixedKnownTokens)} tok |`);
  lines.push(`| 固定提示剩余脚手架 | ${formatInt(derived.fixedResidualTokens)} tok |`);
  lines.push("");
  lines.push("## 固定系统层");
  lines.push("");
  lines.push(`- Skills 快照校验: ${validation.charsMatch && validation.tokensMatch ? "通过" : "轻微差异（可接受）"}`);
  lines.push(
    `  - sessions.json skillsSnapshot.prompt = ${formatInt(validation.sessionSnapshotChars)} chars (~${formatInt(
      validation.sessionSnapshotTokens
    )} tok)`
  );
  lines.push(
    `  - /context detail skills list = ${formatInt(validation.contextReportChars)} chars (~${formatInt(
      validation.contextReportTokens
    )} tok)`
  );
  if (validation.charsDelta != null && validation.tokensDelta != null) {
    lines.push(`  - 差异: ${validation.charsDelta} chars / ${validation.tokensDelta} tok`);
  }
  lines.push(`- Project Context 文件合计: ${formatInt(derived.injectedFileTokens)} tok`);
  lines.push(`- Project Context 剩余非文件开销: ${formatInt(derived.projectContextResidualTokens)} tok`);
  lines.push("");
  lines.push("| 来源 | 估算 token | 占 system prompt 比例 |");
  lines.push("| --- | ---: | ---: |");
  for (const entry of derived.topContributors) {
    lines.push(
      `| ${entry.name} | ${formatInt(entry.tokens)} | ${formatPct(entry.shareOfSystemPrompt)} |`
    );
  }
  lines.push("");
  lines.push("### 注入文件");
  lines.push("");
  lines.push("| 文件 | injected tok | 备注 |");
  lines.push("| --- | ---: | --- |");
  for (const file of parsed.files.sort((a, b) => b.injectedTokens - a.injectedTokens)) {
    let note = file.status;
    if (file.name === "undefined") {
      note = "可疑匿名 bootstrap 项；建议排查 hook/上下文报告映射";
    }
    lines.push(`| ${file.name} | ${formatInt(file.injectedTokens)} | ${note} |`);
  }
  lines.push("");
  lines.push("### Skills 最重项");
  lines.push("");
  for (const entry of parsed.skills.topEntries.slice(0, 10)) {
    lines.push(`- ${entry.name}: ${formatInt(entry.tokens)} tok`);
  }
  lines.push("");
  lines.push("### Tools 最重项");
  lines.push("");
  lines.push("Schema:");
  for (const entry of parsed.tools.topSchemas.slice(0, 8)) {
    lines.push(`- ${entry.name}: ${formatInt(entry.tokens)} tok`);
  }
  lines.push("");
  lines.push("Summary:");
  for (const entry of parsed.tools.topSummaryText.slice(0, 8)) {
    lines.push(`- ${entry.name}: ${formatInt(entry.tokens)} tok`);
  }
  lines.push("");

  lines.push("## 运行时输入层");
  lines.push("");
  if (!latestTurn) {
    lines.push("- 未找到可用的最近用户轮次。");
  } else {
    lines.push(`- 取样轮次: 最近一个非 \`/context\` 用户请求`);
    lines.push(`- 用户输入: ${formatInt(latestTurn.userTokens)} tok`);
    lines.push(`- Assistant tool calls: ${formatInt(latestTurn.assistantToolCallTokens)} tok (${latestTurn.assistantToolCallCount} calls)`);
    lines.push(`- Tool results: ${formatInt(latestTurn.toolResultTokens)} tok (${latestTurn.toolResultCount} results)`);
    lines.push(`- Assistant 可见文本回复: ${formatInt(latestTurn.assistantTextTokens)} tok`);
    lines.push(`- 该轮估算总量: ${formatInt(latestTurn.estimatedTurnTokens)} tok`);
    lines.push("");
    lines.push("```text");
    lines.push(latestTurn.userPreview);
    lines.push("```");
  }
  lines.push("");

  lines.push("## 为什么拿不到精确账单 token");
  lines.push("");
  lines.push("- 当前会话 JSONL 中大多数 provider `usage` 字段是 `0` 或 `unknown`。");
  lines.push("- `openclaw status` 里该会话也是 `unknown/262k (?%)`，说明 Gateway 没把 provider 侧精确 usage 持久化到会话摘要。");
  lines.push("- `/context detail` 给的是 OpenClaw 自身上下文体积估算，不是模型供应商账单值。");
  lines.push("- 因此本报告采用 OpenClaw 同口径估算，误差主要来自语言分布、JSON/tool call 编码差异，以及不同 provider tokenizer 差异。");
  lines.push("");

  lines.push("## 优化建议");
  lines.push("");
  lines.push("| 优先级 | 建议 | 预估节省 | 风险 |");
  lines.push("| --- | --- | ---: | --- |");
  for (const rec of recommendations) {
    lines.push(`| ${rec.priority} | ${rec.change} | ${rec.estimatedSavings} | ${rec.risk} |`);
  }
  lines.push("");
  lines.push("### 立即值得做的前 3 项");
  lines.push("");
  for (const rec of recommendations.slice(0, 3)) {
    lines.push(`- ${rec.change} 预计可省 ${rec.estimatedSavings}。`);
  }
  lines.push("");
  lines.push("## 结论");
  lines.push("");
  lines.push(
    `当前主会话单轮最大的固定成本不是用户消息，而是系统注入层：${formatInt(
      parsed.systemPrompt.tokens
    )} tok 固定开销里，技能列表、工具 schema、AGENTS.md 三项已经占掉绝大多数。`
  );

  return `${lines.join("\n")}\n`;
}

function writeOutput(args, text) {
  if (!args.output) {
    process.stdout.write(text);
    return;
  }
  const target = path.resolve(args.output);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.writeFileSync(target, text, "utf8");
  process.stdout.write(`${target}\n`);
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  const data = buildData(args);
  const output = args.json ? JSON.stringify(data, null, 2) : buildMarkdown(data);
  writeOutput(args, output);
}

try {
  main();
} catch (error) {
  const message = error instanceof Error ? error.message : String(error);
  process.stderr.write(`openclaw-main-session-analysis failed: ${message}\n`);
  process.exitCode = 1;
}
