---
name: self-improvement
description: "Injects self-improvement reminders and backfills unlogged tool failures from session transcripts"
metadata: {"openclaw":{"emoji":"🧠","events":["agent:bootstrap","message:preprocessed"]}}
---

# Self-Improvement Hook

Injects a reminder during bootstrap and backfills unlogged tool failures from the session transcript.

## What It Does

- Fires on `agent:bootstrap` (before workspace files are injected)
- Adds a reminder block to check `.learnings/` for relevant entries
- Prompts the agent to log corrections, errors, and discoveries
- On `message:preprocessed`, scans the current transcript for failed tool calls not yet logged

## Why transcript backfill

OpenClaw internal hooks do not expose a native `tool:complete` event.
To keep automatic error logging working, this hook backfills failed tool results
from the transcript on the next inbound message or bootstrap cycle.

## Configuration

No configuration needed. Enable with:

```bash
openclaw hooks enable self-improvement
```
