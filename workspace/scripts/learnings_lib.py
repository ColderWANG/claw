#!/opt/homebrew/Caskroom/miniconda/base/envs/claw/bin/python3
"""
learnings_lib.py — 共享库：.learnings/ Markdown 文件的解析、序列化和维护操作。

仅依赖 Python 标准库，运行在 claw conda 环境 (Python 3.11)。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

# ── Constants ──────────────────────────────────────────────────

LEARNINGS_FILES = ("ERRORS.md", "LEARNINGS.md", "FEATURE_REQUESTS.md")
STALE_THRESHOLD_DAYS = 30
PRUNE_THRESHOLD_DAYS = 90
PROMOTION_RECURRENCE_THRESHOLD = 3
MAX_ENTRIES_FOR_MERGE = 200
MAX_BACKUPS = 5

BEIJING_TZ = timezone(timedelta(hours=8))

# ── Data structures ────────────────────────────────────────────

@dataclass
class Entry:
    raw: str
    id: Optional[str] = None
    title: str = ""
    logged: Optional[str] = None
    logged_date: Optional[datetime] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    area: Optional[str] = None
    summary: Optional[str] = None
    error: Optional[str] = None
    tool_name: Optional[str] = None
    signature: Optional[str] = None
    recurrence_count: int = 1
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None
    sections: dict[str, str] = field(default_factory=dict)
    modified: bool = False


# ── Time helpers ───────────────────────────────────────────────

def to_beijing_time(dt: Optional[datetime] = None) -> str:
    if dt is None:
        dt = datetime.now(BEIJING_TZ)
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(BEIJING_TZ).isoformat(timespec="milliseconds")


def today_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")


# ── Markdown parsing ──────────────────────────────────────────

RE_HEADER = re.compile(r"^## \[([A-Z]+-\d{8}-[A-Z0-9]+)\]\s+(.+)$", re.MULTILINE)
RE_META = re.compile(r"^\*\*(\w[\w\s-]*)\*\*:\s*(.+)$")
RE_SECTION = re.compile(r"^### (.+)$")


def split_on_separators(content: str) -> list[str]:
    """Split markdown on `---` separators, respecting code fences."""
    blocks: list[str] = []
    current: list[str] = []
    in_fence = False

    for line in content.split("\n"):
        stripped = line.rstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
        if not in_fence and re.match(r"^---\s*$", line):
            blocks.append("\n".join(current))
            current = []
        else:
            current.append(line)

    if current:
        blocks.append("\n".join(current))
    return blocks


def parse_entry_block(block: str) -> Optional[Entry]:
    """Parse a single markdown entry block into an Entry."""
    m = RE_HEADER.search(block)
    if not m:
        return None

    entry = Entry(raw=block, id=m.group(1), title=m.group(2).strip())

    # Parse **Key**: value metadata
    for line in block.split("\n"):
        mm = RE_META.match(line.strip())
        if mm:
            key = mm.group(1).strip().lower()
            val = mm.group(2).strip()
            if key == "logged":
                entry.logged = val
                try:
                    entry.logged_date = datetime.fromisoformat(val)
                except (ValueError, TypeError):
                    pass
            elif key == "priority":
                entry.priority = val
            elif key == "status":
                entry.status = val
            elif key == "area":
                entry.area = val

    # Parse ### sections
    current_section: Optional[str] = None
    section_lines: list[str] = []
    for line in block.split("\n"):
        sm = RE_SECTION.match(line.strip())
        if sm:
            if current_section:
                entry.sections[current_section] = "\n".join(section_lines).strip()
            current_section = sm.group(1).strip()
            section_lines = []
        elif current_section is not None:
            section_lines.append(line)
    if current_section:
        entry.sections[current_section] = "\n".join(section_lines).strip()

    # Extract key fields from sections
    entry.summary = entry.sections.get("Summary")

    error_section = entry.sections.get("Error", "")
    code_m = re.search(r"```[\s\S]*?\n([\s\S]*?)```", error_section)
    entry.error = code_m.group(1).strip() if code_m else (error_section.strip() or None)

    ctx = entry.sections.get("Context", "")
    tool_m = re.search(r"^-\s*Tool:\s*(.+)", ctx, re.MULTILINE)
    entry.tool_name = tool_m.group(1).strip() if tool_m else None

    meta = entry.sections.get("Metadata", "")
    sig_m = re.search(r"^-\s*Signature:\s*(\S+)", meta, re.MULTILINE)
    entry.signature = sig_m.group(1) if sig_m else None
    rc_m = re.search(r"^-\s*Recurrence-Count:\s*(\d+)", meta, re.MULTILINE)
    if rc_m:
        entry.recurrence_count = int(rc_m.group(1))
    fs_m = re.search(r"^-\s*First-Seen:\s*(\S+)", meta, re.MULTILINE)
    entry.first_seen = fs_m.group(1) if fs_m else None
    ls_m = re.search(r"^-\s*Last-Seen:\s*(\S+)", meta, re.MULTILINE)
    entry.last_seen = ls_m.group(1) if ls_m else None

    return entry


def parse_learnings_file(file_path: str | Path) -> tuple[str, list[Entry]]:
    """Parse a .learnings/ markdown file into (preamble, entries)."""
    fp = Path(file_path)
    if not fp.exists():
        return "", []

    content = fp.read_text("utf-8")
    blocks = split_on_separators(content)
    preamble = ""
    entries: list[Entry] = []
    found_first = False

    for block in blocks:
        if not found_first and not RE_HEADER.search(block):
            preamble += ("\n---\n" if preamble else "") + block
        else:
            found_first = True
            entry = parse_entry_block(block)
            if entry:
                entries.append(entry)
            elif block.strip():
                preamble += "\n---\n" + block

    return preamble, entries


# ── Markdown serialization ─────────────────────────────────────

def rebuild_entry_raw(entry: Entry) -> str:
    """Rebuild a modified entry's raw text from structured fields."""
    lines = [f"## [{entry.id}] {entry.title}", ""]
    if entry.logged:
        lines.append(f"**Logged**: {entry.logged}")
    if entry.priority:
        lines.append(f"**Priority**: {entry.priority}")
    if entry.status:
        lines.append(f"**Status**: {entry.status}")
    if entry.area:
        lines.append(f"**Area**: {entry.area}")

    for name, content in entry.sections.items():
        lines.append("")
        lines.append(f"### {name}")
        if name == "Metadata":
            seen: set[str] = set()
            for ml in content.split("\n"):
                if re.match(r"^-\s*Recurrence-Count:", ml):
                    seen.add("rc")
                    lines.append(f"- Recurrence-Count: {entry.recurrence_count}")
                elif re.match(r"^-\s*First-Seen:", ml):
                    seen.add("fs")
                    lines.append(f"- First-Seen: {entry.first_seen or today_str()}")
                elif re.match(r"^-\s*Last-Seen:", ml):
                    seen.add("ls")
                    lines.append(f"- Last-Seen: {entry.last_seen or today_str()}")
                else:
                    lines.append(ml)
            if "rc" not in seen:
                lines.append(f"- Recurrence-Count: {entry.recurrence_count}")
            if "fs" not in seen:
                lines.append(f"- First-Seen: {entry.first_seen or today_str()}")
            if "ls" not in seen:
                lines.append(f"- Last-Seen: {entry.last_seen or today_str()}")
        else:
            lines.append(content)

    return "\n".join(lines)


def serialize_entries(preamble: str, entries: list[Entry]) -> str:
    """Serialize preamble + entries back to markdown."""
    out = preamble.rstrip() + "\n"
    for entry in entries:
        if not entry.id and entry.raw:
            out += "\n" + entry.raw.strip() + "\n\n---\n"
            continue
        if entry.modified:
            out += "\n" + rebuild_entry_raw(entry) + "\n\n---\n"
        else:
            out += "\n" + entry.raw.strip() + "\n\n---\n"
    return out


def atomic_write(file_path: str | Path, content: str) -> None:
    """Write atomically via tmp + rename."""
    fp = Path(file_path)
    tmp = fp.with_name(f".tmp.{os.getpid()}.{int(datetime.now().timestamp() * 1000)}")
    try:
        tmp.write_text(content, "utf-8")
        tmp.rename(fp)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


# ── Maintenance operations ─────────────────────────────────────

def normalize_error_pattern(entry: Entry) -> str:
    """Normalize tool + error into a SHA256 dedup key."""
    tool = (entry.tool_name or entry.title or "unknown").lower().strip()
    error = (entry.error or entry.summary or "").lower()
    # Normalize volatile parts
    error = re.sub(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}[:\d.]*", "<TS>", error)
    error = re.sub(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "<UUID>", error)
    error = re.sub(r"\b[0-9a-f]{8,}\b", "<HASH>", error)
    error = re.sub(r"sessions/[\w-]+", "sessions/<SID>", error)
    error = re.sub(r":\d+:\d+", ":<LINE>", error)
    error = re.sub(r'"\/[^"]*"', '"<PATH>"', error)
    error = re.sub(r"'\/[^']*'", "'<PATH>'", error)
    error = re.sub(r"\/(?:[\w.-]+\/){2,}[\w.-]*", "<PATH>", error)
    error = re.sub(r"\s+", " ", error).strip()[:200]
    return hashlib.sha256(f"{tool}|{error}".encode()).hexdigest()[:16]


def merge_duplicates(entries: list[Entry]) -> tuple[list[Entry], int]:
    """Merge entries with the same normalized error pattern. Returns (merged, count)."""
    if len(entries) > MAX_ENTRIES_FOR_MERGE:
        return entries, 0

    groups: dict[str, list[Entry]] = {}
    no_id: list[Entry] = []
    for e in entries:
        if not e.id:
            no_id.append(e)
            continue
        pat = normalize_error_pattern(e)
        groups.setdefault(pat, []).append(e)

    result: list[Entry] = []
    merge_count = 0

    for group in groups.values():
        if len(group) == 1:
            result.append(group[0])
            continue

        # Keep newest
        group.sort(key=lambda e: (e.logged_date or datetime.min.replace(tzinfo=timezone.utc)), reverse=True)
        survivor = group[0]
        total_rc = sum(e.recurrence_count for e in group)
        dates = [e.logged_date for e in group if e.logged_date]
        oldest = min(dates).strftime("%Y-%m-%d") if dates else None
        newest = max(dates).strftime("%Y-%m-%d") if dates else None
        merged_ids = [e.id for e in group[1:] if e.id]

        survivor.recurrence_count = max(total_rc, len(group))
        if oldest:
            survivor.first_seen = oldest
        if newest:
            survivor.last_seen = newest

        # Add See Also
        meta = survivor.sections.get("Metadata", "")
        if merged_ids:
            meta += f"\n- See Also: {', '.join(merged_ids)} (merged)"
            survivor.sections["Metadata"] = meta

        survivor.modified = True
        result.append(survivor)
        merge_count += len(group) - 1

    result.extend(no_id)
    return result, merge_count


def archive_stale(entries: list[Entry], threshold_days: int = STALE_THRESHOLD_DAYS) -> int:
    """Mark pending entries older than threshold as archived. Returns count."""
    cutoff = datetime.now(BEIJING_TZ) - timedelta(days=threshold_days)
    count = 0
    for e in entries:
        if not e.id or not e.logged_date:
            continue
        ld = e.logged_date if e.logged_date.tzinfo else e.logged_date.replace(tzinfo=BEIJING_TZ)
        if e.status == "pending" and ld < cutoff:
            e.status = "archived"
            e.modified = True
            count += 1
    return count


def prune_old_archives(entries: list[Entry], threshold_days: int = PRUNE_THRESHOLD_DAYS) -> tuple[list[Entry], int]:
    """Remove archived entries older than threshold. Returns (kept, pruned_count)."""
    cutoff = datetime.now(BEIJING_TZ) - timedelta(days=threshold_days)
    kept: list[Entry] = []
    pruned = 0
    for e in entries:
        if e.status == "archived" and e.logged_date:
            ld = e.logged_date if e.logged_date.tzinfo else e.logged_date.replace(tzinfo=BEIJING_TZ)
            if ld < cutoff:
                pruned += 1
                continue
        kept.append(e)
    return kept, pruned


def identify_promotion_candidates(entries: list[Entry]) -> list[Entry]:
    """Find entries with high recurrence that should be promoted."""
    return [
        e for e in entries
        if e.id and e.recurrence_count >= PROMOTION_RECURRENCE_THRESHOLD and e.status == "pending"
    ]


def update_promotion_section(preamble: str, candidates: list[Entry]) -> str:
    """Add/update Promotion Candidates section in preamble."""
    if not candidates:
        return preamble

    lines = [
        "",
        "## Promotion Candidates",
        "",
        "以下条目复现 >= 3 次，建议 promote 到 SOUL.md / TOOLS.md / AGENTS.md：",
        "",
    ]
    for c in candidates:
        lines.append(f"- **[{c.id}]** (复现: {c.recurrence_count}) {c.summary or c.title}")
    lines.append("")

    marker = "## Promotion Candidates"
    idx = preamble.find(marker)
    if idx >= 0:
        rest = preamble[idx + len(marker):]
        next_h2 = rest.find("\n## ")
        if next_h2 >= 0:
            return preamble[:idx] + "\n".join(lines) + rest[next_h2:]
        return preamble[:idx] + "\n".join(lines)
    return preamble.rstrip() + "\n" + "\n".join(lines)


def create_backup(learnings_dir: str | Path) -> Path:
    """Create a timestamped backup of all learnings files."""
    ld = Path(learnings_dir)
    backup_dir = ld / ".backup"
    backup_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now(BEIJING_TZ).strftime("%Y-%m-%dT%H-%M-%S")
    this_backup = backup_dir / ts
    this_backup.mkdir(exist_ok=True)

    for f in LEARNINGS_FILES:
        src = ld / f
        if src.exists():
            shutil.copy2(src, this_backup / f)

    # Rotate old backups
    dirs = sorted(
        [d for d in backup_dir.iterdir() if d.is_dir()],
        key=lambda d: d.name,
        reverse=True,
    )
    for old in dirs[MAX_BACKUPS:]:
        shutil.rmtree(old, ignore_errors=True)

    return this_backup


# ── State management ───────────────────────────────────────────

def load_state(state_file: str | Path) -> dict:
    fp = Path(state_file)
    if fp.exists():
        try:
            data = json.loads(fp.read_text("utf-8"))
            data.setdefault("processedSignatures", [])
            data.setdefault("lastMaintenanceRun", None)
            data.setdefault("maintenanceStats", {
                "lastMerged": 0, "lastArchived": 0, "lastPruned": 0,
                "lastPromoted": 0, "totalRuns": 0,
            })
            return data
        except (json.JSONDecodeError, OSError):
            pass
    return {
        "processedSignatures": [],
        "lastMaintenanceRun": None,
        "maintenanceStats": {
            "lastMerged": 0, "lastArchived": 0, "lastPruned": 0,
            "lastPromoted": 0, "totalRuns": 0,
        },
    }


def save_state(state_file: str | Path, state: dict) -> None:
    Path(state_file).write_text(json.dumps(state, indent=2, ensure_ascii=False), "utf-8")
