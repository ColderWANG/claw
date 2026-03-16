#!/usr/bin/env python3
"""
Sync skills directory to ontology knowledge graph.

Usage:
    python sync_skills.py [--dry-run] [--force]

Options:
    --dry-run   Show what would be changed without applying
    --force     Re-create all skills (default: only add new/updated)
"""

import argparse
import json
import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, List, Any

SKILLS_DIR = Path.home() / ".openclaw" / "workspace" / "skills"
GRAPH_PATH = Path.home() / ".openclaw" / "workspace" / "memory" / "ontology" / "graph.jsonl"


def get_skill_info(skill_path: Path) -> Optional[Dict[str, Any]]:
    """Extract skill metadata from SKILL.md frontmatter."""
    skill_md = skill_path / "SKILL.md"
    if not skill_md.exists():
        return None
    
    content = skill_md.read_text()
    if not content.startswith("---"):
        return None
    
    # Parse YAML frontmatter
    try:
        lines = content.split("\n")
        yaml_lines = []
        in_yaml = False
        for line in lines[1:]:  # Skip first ---
            if line.strip() == "---":
                break
            yaml_lines.append(line)
        
        info = {"name": skill_path.name, "location": str(skill_path)}
        for yaml_line in yaml_lines:
            if ":" in yaml_line:
                key, value = yaml_line.split(":", 1)
                key = key.strip()
                value = value.strip().strip('"\'')
                if key in ["name", "description", "location"]:
                    info[key] = value
        
        return info if "name" in info else None
    except Exception as e:
        print(f"  ⚠️  Error parsing {skill_path.name}: {e}")
        return None


def load_graph() -> List[Dict[str, Any]]:
    """Load existing graph entries."""
    if not GRAPH_PATH.exists():
        return []
    
    entries = []
    for line in GRAPH_PATH.read_text().strip().split("\n"):
        if line.strip():
            entries.append(json.loads(line))
    return entries


def save_graph(entries: List[Dict[str, Any]]):
    """Save graph entries."""
    GRAPH_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(GRAPH_PATH, "w") as f:
        for entry in entries:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def get_existing_skills(entries: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Get existing skill entities from graph."""
    skills = {}
    for entry in entries:
        if entry.get("op") == "create":
            entity = entry.get("entity", {})
            if entity.get("type") == "Skill":
                props = entity.get("properties", {})
                skills[props.get("name", "")] = {
                    "id": entity.get("id"),
                    "location": props.get("location", ""),
                    "description": props.get("description", ""),
                }
    return skills


def compute_hash(content: str) -> str:
    """Compute hash of content for change detection."""
    return hashlib.md5(content.encode()).hexdigest()[:8]


def sync_skills(dry_run: bool = False, force: bool = False):
    """Sync skills directory to ontology graph."""
    print(f"🔍 Scanning skills in {SKILLS_DIR}...\n")
    
    # Load existing graph
    entries = load_graph()
    existing_skills = get_existing_skills(entries)
    
    # Scan skills directory
    new_skills = []
    updated_skills = []
    
    for skill_path in sorted(SKILLS_DIR.iterdir()):
        if not skill_path.is_dir() or skill_path.name.startswith("."):
            continue
        
        info = get_skill_info(skill_path)
        if not info:
            continue
        
        skill_name = info["name"]
        
        # Check if skill exists
        if skill_name not in existing_skills:
            new_skills.append(info)
        elif force or existing_skills[skill_name]["location"] != info["location"]:
            info["existing_id"] = existing_skills[skill_name]["id"]
            updated_skills.append(info)
    
    # Report
    print(f"📊 Summary:")
    print(f"   Existing skills in graph: {len(existing_skills)}")
    print(f"   New skills to add: {len(new_skills)}")
    print(f"   Skills to update: {len(updated_skills)}\n")
    
    if dry_run:
        print("🧪 DRY RUN - No changes applied\n")
        if new_skills:
            print("Would ADD:")
            for s in new_skills:
                print(f"   + {s['name']}: {s.get('description', 'N/A')}")
        if updated_skills:
            print("Would UPDATE:")
            for s in updated_skills:
                print(f"   ~ {s['name']}")
        return
    
    # Add new skills
    for skill in new_skills:
        skill_id = f"skill_{uuid.uuid4().hex[:6]}"
        entry = {
            "op": "create",
            "entity": {
                "id": skill_id,
                "type": "Skill",
                "properties": {
                    "name": skill["name"],
                    "description": skill.get("description", ""),
                    "location": skill["location"],
                },
                "created": datetime.now(timezone.utc).isoformat(),
                "updated": datetime.now(timezone.utc).isoformat(),
            },
        }
        entries.append(entry)
        print(f"✅ Added: {skill['name']}")
    
    # Update existing skills (optional - usually skills don't change location)
    for skill in updated_skills:
        # Find and update the entry
        for entry in entries:
            if entry.get("op") == "create" and entry.get("entity", {}).get("id") == skill.get("existing_id"):
                entity = entry["entity"]
                entity["properties"]["location"] = skill["location"]
                entity["properties"]["description"] = skill.get("description", entity["properties"].get("description", ""))
                entity["updated"] = datetime.now(timezone.utc).isoformat()
                print(f"🔄 Updated: {skill['name']}")
                break
    
    # Save graph
    save_graph(entries)
    print(f"\n💾 Saved to {GRAPH_PATH}")
    print(f"   Total entries: {len(entries)}")


def main():
    parser = argparse.ArgumentParser(description="Sync skills to ontology graph")
    parser.add_argument("--dry-run", action="store_true", help="Show changes without applying")
    parser.add_argument("--force", action="store_true", help="Re-create all skills")
    args = parser.parse_args()
    
    sync_skills(dry_run=args.dry_run, force=args.force)


if __name__ == "__main__":
    main()
