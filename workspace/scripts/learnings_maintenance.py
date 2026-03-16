#!/opt/homebrew/Caskroom/miniconda/base/envs/claw/bin/python3
"""
learnings_maintenance.py — 定时维护 .learnings/ 文件。

用于 openclaw cron 定时任务（agentTurn），执行：
1. 备份 .learnings/ 文件
2. ERRORS.md 去重合并
3. 归档 >30 天 pending 条目
4. 删除 >90 天 archived 条目
5. 标记 promotion candidates
6. 输出 JSON 维护报告

用法：
  /opt/homebrew/Caskroom/miniconda/base/envs/claw/bin/python3 learnings_maintenance.py [workspace_dir]

默认 workspace_dir: ~/.openclaw/workspace
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Add scripts dir to path for local import
sys.path.insert(0, str(Path(__file__).parent))

from learnings_lib import (
    LEARNINGS_FILES,
    archive_stale,
    atomic_write,
    create_backup,
    identify_promotion_candidates,
    load_state,
    merge_duplicates,
    parse_learnings_file,
    prune_old_archives,
    save_state,
    serialize_entries,
    to_beijing_time,
    update_promotion_section,
)


def run_maintenance(workspace_dir: str | Path) -> dict:
    """Execute full maintenance cycle. Returns stats dict."""
    ws = Path(workspace_dir)
    learnings_dir = ws / ".learnings"

    if not learnings_dir.exists():
        return {"skipped": True, "reason": "learnings dir not found"}

    state_file = learnings_dir / ".self-improvement-state.json"
    state = load_state(state_file)

    # Create backup
    try:
        backup_path = create_backup(learnings_dir)
    except Exception as e:
        return {"error": f"backup failed: {e}"}

    stats = {"merged": 0, "archived": 0, "pruned": 0, "promoted": 0, "backup": str(backup_path)}

    for fname in LEARNINGS_FILES:
        fpath = learnings_dir / fname
        if not fpath.exists():
            continue

        try:
            preamble, entries = parse_learnings_file(fpath)
            if not entries:
                continue

            # Merge duplicates (ERRORS.md only)
            if fname == "ERRORS.md":
                entries, mc = merge_duplicates(entries)
                stats["merged"] += mc

            # Archive stale
            ac = archive_stale(entries)
            stats["archived"] += ac

            # Prune old archives
            entries, pc = prune_old_archives(entries)
            stats["pruned"] += pc

            # Promotion candidates (ERRORS.md only)
            if fname == "ERRORS.md":
                candidates = identify_promotion_candidates(entries)
                if candidates:
                    preamble = update_promotion_section(preamble, candidates)
                    stats["promoted"] += len(candidates)

            # Write back if anything changed
            any_modified = any(e.modified for e in entries)
            if any_modified or stats["merged"] > 0 or stats["pruned"] > 0 or stats["promoted"] > 0:
                content = serialize_entries(preamble, entries)
                atomic_write(fpath, content)

        except Exception as e:
            stats[f"error_{fname}"] = str(e)

    # Update state
    state["lastMaintenanceRun"] = to_beijing_time()
    prev_runs = state.get("maintenanceStats", {}).get("totalRuns", 0)
    state["maintenanceStats"] = {
        "lastMerged": stats["merged"],
        "lastArchived": stats["archived"],
        "lastPruned": stats["pruned"],
        "lastPromoted": stats["promoted"],
        "totalRuns": prev_runs + 1,
    }
    save_state(state_file, state)

    return stats


def main():
    if len(sys.argv) > 1:
        workspace_dir = sys.argv[1]
    else:
        workspace_dir = Path.home() / ".openclaw" / "workspace"

    stats = run_maintenance(workspace_dir)
    print(json.dumps(stats, indent=2, ensure_ascii=False))

    if stats.get("error"):
        sys.exit(1)


if __name__ == "__main__":
    main()
