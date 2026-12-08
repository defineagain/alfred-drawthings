#!/usr/bin/env python3
"""
Alfred 5 Script Filter Dashboard for Draw Things Saved Presets Sync.
Keyword: dt:sync

Interactive Views:
  - dt:sync                   -> Root sync dashboard (Sync All, Scripts, Presets, Header, Watcher, Paths)
  - dt:sync scripts [filter]  -> Browse .js scripts sorted by mtime, inject/sync header, copy to clipboard
  - dt:sync presets [filter]  -> Browse saved Draw Things presets, copy loadPreset()/JSON, import to Shoot Types
  - dt:sync paths [...]       -> Inspect & override custom_configs.json and Scripts/ paths
  - dt:sync <query>           -> Unified quick search across scripts and presets
"""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import sys
from typing import List

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import alfred_output, load_config
from preset_sync import (
    discover_scripts,
    format_preset_summary,
    get_custom_configs_path,
    get_drawthings_scripts_dir,
    get_launchagent_status,
    inspect_presets_source,
    load_sync_state,
)


def _icon() -> dict:
    return {"path": "icon.png"}


def _back_item() -> dict:
    return {
        "title": "⬅️ Back to Preset Sync Dashboard",
        "subtitle": "Press Tab to return to main dt:sync dashboard",
        "autocomplete": "",
        "valid": False,
        "icon": _icon(),
    }


def _script_item(script: dict) -> dict:
    name = script["name"]
    path = script["path"]
    has_markers = script["has_markers"]
    in_sync = script["in_sync"]
    mtime_str = datetime.fromtimestamp(script["mtime"]).strftime("%Y-%m-%d %H:%M")

    if in_sync:
        badge = "✅ Synced"
        action_hint = "Enter: Re-sync"
    elif has_markers:
        badge = "🟠 Needs Sync"
        action_hint = "Enter: Sync SAVED_PRESETS"
    else:
        badge = "➕ No Header"
        action_hint = "Enter: Inject header & sync"

    return {
        "title": f"{badge} — {name}",
        "subtitle": f"Modified: {mtime_str} | {action_hint} | Cmd: Sync & Copy | Alt: Reveal | Ctrl: Edit",
        "arg": json.dumps(
            {
                "action": "sync_script",
                "script_path": path,
                "inject_if_missing": True,
                "copy_to_clipboard": False,
            }
        ),
        "autocomplete": f"scripts {name}",
        "icon": _icon(),
        "mods": {
            "cmd": {
                "valid": True,
                "arg": json.dumps(
                    {
                        "action": "sync_script",
                        "script_path": path,
                        "inject_if_missing": True,
                        "copy_to_clipboard": True,
                    }
                ),
                "subtitle": f"📋 [Cmd+Enter]: Inject/sync '{name}' AND copy full updated script to clipboard",
            },
            "alt": {
                "valid": True,
                "arg": json.dumps({"action": "reveal_path", "path": path}),
                "subtitle": f"📂 [Alt+Enter]: Reveal '{name}' in Finder",
            },
            "ctrl": {
                "valid": True,
                "arg": json.dumps({"action": "open_path", "path": path}),
                "subtitle": f"📝 [Ctrl+Enter]: Open '{name}' in default editor",
            },
        },
    }


def _preset_item(entry: dict) -> dict:
    name = entry["name"]
    cfg = entry["configuration"]
    summary = format_preset_summary(entry)
    pretty_json = json.dumps(cfg, indent=2, sort_keys=True)

    return {
        "title": f"🎛️ {name}",
        "subtitle": f"{summary} | Enter: Copy loadPreset() | Cmd: Raw JSON | Alt: Import Shoot",
        "arg": json.dumps({"action": "copy_preset_snippet", "name": name}),
        "autocomplete": f"presets {name}",
        "text": {
            "copy": pretty_json,
            "largetype": pretty_json,
        },
        "icon": _icon(),
        "mods": {
            "cmd": {
                "valid": True,
                "arg": json.dumps({"action": "copy_preset_json", "name": name}),
                "subtitle": f"📋 [Cmd+Enter]: Copy raw Draw Things config JSON for '{name}'",
            },
            "alt": {
                "valid": True,
                "arg": json.dumps({"action": "import_preset_to_shoot", "name": name}),
                "subtitle": f"🎬 [Alt+Enter]: Import '{name}' into alfred-drawthings Shoot Types",
            },
        },
    }


def _build_dashboard(
    configs_path: Path,
    scripts_dir: Path,
    source: dict,
    scripts: List[dict],
    watcher: dict,
    state: dict,
) -> List[dict]:
    items: List[dict] = []
    presets_count = len(source["presets_map"])
    marked = [s for s in scripts if s["has_markers"]]
    out_of_date = [s for s in marked if not s["in_sync"]]
    unmarked_cnt = len(scripts) - len(marked)
    synced_cnt = len(marked) - len(out_of_date)

    # 1. Sync All Marked Scripts Now (or warning if custom_configs.json missing/invalid)
    if not source["exists"] or not source["valid"]:
        items.append(
            {
                "title": "⚠️ Draw Things custom_configs.json Not Ready",
                "subtitle": f"{source['error']} — Open Alfred Workflow Config or run 'dt:sync paths'",
                "autocomplete": "paths ",
                "valid": False,
                "icon": _icon(),
            }
        )
    else:
        if out_of_date:
            sync_status = f"{len(out_of_date)} need sync"
        elif marked:
            sync_status = "All marked scripts up to date"
        else:
            sync_status = "No marked scripts yet"
        last_iso = state.get("last_sync_iso", "Never")
        items.append(
            {
                "title": "🔄 Sync All Marked Scripts & CLI Shoots Now",
                "subtitle": f"{presets_count} presets | {len(marked)}/{len(scripts)} marked ({sync_status}) + CLI shoots | Last sync: {last_iso}",
                "arg": json.dumps({"action": "sync_all"}),
                "icon": _icon(),
                "mods": {
                    "cmd": {
                        "valid": True,
                        "arg": json.dumps({"action": "copy_header", "populated": True}),
                        "subtitle": "📋 [Cmd+Enter]: Copy populated synced-presets header + loadPreset() to clipboard",
                    }
                },
            }
        )

    # 2. Scripts browser
    items.append(
        {
            "title": f"📜 Draw Things Scripts ({len(scripts)} found)",
            "subtitle": f"Synced: {synced_cnt} | Needs sync: {len(out_of_date)} | No header: {unmarked_cnt} — Tab/Enter to browse & inject",
            "autocomplete": "scripts ",
            "valid": False,
            "icon": _icon(),
        }
    )

    # 3. Presets browser
    items.append(
        {
            "title": f"🎛️ Saved Draw Things Presets ({presets_count} presets)",
            "subtitle": "Search presets, copy loadPreset() snippets, inspect Large Type JSON, or import to Shoot Types",
            "autocomplete": "presets ",
            "valid": False,
            "icon": _icon(),
        }
    )

    # 4. Copy Header Block
    items.append(
        {
            "title": "📋 Copy Synced-Presets Header Block",
            "subtitle": f"Enter: Copy header with {presets_count} presets + loadPreset() | Cmd+Enter: Empty template",
            "arg": json.dumps({"action": "copy_header", "populated": True}),
            "icon": _icon(),
            "mods": {
                "cmd": {
                    "valid": True,
                    "arg": json.dumps({"action": "copy_header", "populated": False}),
                    "subtitle": "📋 [Cmd+Enter]: Copy empty synced-presets template header to clipboard",
                }
            },
        }
    )

    # 5. Background Auto-Sync Watcher (launchd)
    if watcher["installed"]:
        loaded_label = "Loaded" if watcher["loaded"] else "Plist installed (not loaded)"
        watcher_sub = f"ON ({loaded_label}) watching {configs_path.parent} — Press Enter to disable"
        watcher_title = "⚡ Background Auto-Sync Watcher (launchd): ON"
    else:
        watcher_sub = f"Auto-syncs marked scripts whenever Draw Things saves a preset in {configs_path.parent.name}/ — Press Enter to enable"
        watcher_title = "⚡ Background Auto-Sync Watcher (launchd): OFF"

    items.append(
        {
            "title": watcher_title,
            "subtitle": watcher_sub,
            "arg": json.dumps({"action": "toggle_watcher"}),
            "icon": _icon(),
        }
    )

    # 6. Paths & Diagnostics
    cfg_badge = "✅" if source["exists"] and source["valid"] else "❌"
    scr_badge = "✅" if scripts_dir.exists() else "❌"
    items.append(
        {
            "title": "⚙️ Sync Paths & Diagnostics",
            "subtitle": f"Configs {cfg_badge}: {configs_path} | Scripts {scr_badge}: {scripts_dir}",
            "autocomplete": "paths ",
            "valid": False,
            "icon": _icon(),
        }
    )

    return items


def _build_scripts_view(scripts: List[dict], scripts_dir: Path, filter_str: str) -> List[dict]:
    items: List[dict] = []
    fltr = filter_str.strip().lower()

    for s in scripts:
        if fltr and fltr not in s["name"].lower():
            continue
        items.append(_script_item(s))

    if not items:
        if not scripts_dir.exists():
            items.append(
                {
                    "title": f"❌ Scripts folder not found: {scripts_dir}",
                    "subtitle": "Configure DRAWTHINGS_SCRIPTS_DIR in Alfred Workflow Config or via 'dt:sync paths scripts <path>'",
                    "autocomplete": "paths scripts ",
                    "valid": False,
                    "icon": _icon(),
                }
            )
        elif fltr:
            items.append(
                {
                    "title": f"No scripts matching '{filter_str}'",
                    "subtitle": f"Searched {len(scripts)} .js file(s) in {scripts_dir}",
                    "valid": False,
                    "icon": _icon(),
                }
            )
        else:
            items.append(
                {
                    "title": "No .js scripts found in Draw Things Scripts folder",
                    "subtitle": f"Folder: {scripts_dir} — Press Enter to open folder in Finder",
                    "arg": json.dumps({"action": "open_path", "path": str(scripts_dir)}),
                    "icon": _icon(),
                }
            )

    items.append(_back_item())
    return items


def _build_presets_view(source: dict, configs_path: Path, filter_str: str) -> List[dict]:
    items: List[dict] = []
    fltr = filter_str.strip().lower()

    if not source["exists"] or not source["valid"]:
        items.append(
            {
                "title": "⚠️ Cannot Load Saved Presets",
                "subtitle": f"{source['error']} — Configure path via 'dt:sync paths'",
                "autocomplete": "paths configs ",
                "valid": False,
                "icon": _icon(),
            }
        )
        items.append(_back_item())
        return items

    for entry in source["entries"]:
        summary = format_preset_summary(entry)
        if fltr:
            haystack = f"{entry['name']} {summary}".lower()
            if fltr not in haystack:
                continue
        items.append(_preset_item(entry))

    if not items:
        items.append(
            {
                "title": f"No saved presets matching '{filter_str}'" if fltr else "No saved presets found",
                "subtitle": f"Source: {configs_path} — Save a configuration in Draw Things (••• → Save As)",
                "valid": False,
                "icon": _icon(),
            }
        )

    items.append(_back_item())
    return items


def _build_paths_view(
    configs_path: Path,
    scripts_dir: Path,
    source: dict,
    scripts: List[dict],
    watcher: dict,
    sub_query: str,
) -> List[dict]:
    items: List[dict] = []
    sub_parts = sub_query.strip().split(maxsplit=1)

    if len(sub_parts) == 2:
        target_alias = sub_parts[0].lower()
        new_value = sub_parts[1].strip()
        if target_alias in ("configs", "config", "custom_configs"):
            items.append(
                {
                    "title": f"💾 Set Custom Configs Path to '{new_value}'",
                    "subtitle": "Press Enter to save (accepts file path, folder path, or 'reset')",
                    "arg": json.dumps(
                        {
                            "action": "set_sync_path",
                            "key": "custom_configs_path",
                            "value": new_value,
                        }
                    ),
                    "icon": _icon(),
                }
            )
            items.append(_back_item())
            return items

        if target_alias in ("scripts", "script"):
            items.append(
                {
                    "title": f"💾 Set Draw Things Scripts Folder to '{new_value}'",
                    "subtitle": "Press Enter to save (accepts folder path or 'reset')",
                    "arg": json.dumps(
                        {
                            "action": "set_sync_path",
                            "key": "drawthings_scripts_dir",
                            "value": new_value,
                        }
                    ),
                    "icon": _icon(),
                }
            )
            items.append(_back_item())
            return items

    cfg_badge = "✅ Found" if source["exists"] and source["valid"] else "❌ Issue"
    scr_badge = "✅ Found" if scripts_dir.exists() else "❌ Missing"
    watch_badge = "✅ Installed" if watcher["installed"] else "⚪ Not Installed"

    items.append(
        {
            "title": f"📄 Presets File ({cfg_badge}): {configs_path}",
            "subtitle": (
                f"{len(source['presets_map'])} presets | Enter: Reveal in Finder | "
                "Type 'dt:sync paths configs <path>' to override"
            ),
            "arg": json.dumps({"action": "reveal_path", "path": str(configs_path)}),
            "autocomplete": "paths configs ",
            "icon": _icon(),
        }
    )

    items.append(
        {
            "title": f"📁 Scripts Folder ({scr_badge}): {scripts_dir}",
            "subtitle": (
                f"{len(scripts)} .js file(s) | Enter: Open in Finder | "
                "Type 'dt:sync paths scripts <path>' to override"
            ),
            "arg": json.dumps({"action": "open_path", "path": str(scripts_dir)}),
            "autocomplete": "paths scripts ",
            "icon": _icon(),
        }
    )

    watch_dirs = ", ".join(watcher["watch_paths"]) or str(configs_path.parent)
    items.append(
        {
            "title": f"🛠️ LaunchAgent Watcher ({watch_badge}): {watcher['plist_path']}",
            "subtitle": f"WatchPaths: {watch_dirs} | Enter: Toggle background watcher",
            "arg": json.dumps({"action": "toggle_watcher"}),
            "icon": _icon(),
        }
    )

    items.append(_back_item())
    return items


def _build_quick_search(source: dict, scripts: List[dict], raw_query: str) -> List[dict]:
    items: List[dict] = []
    q_lower = raw_query.strip().lower()

    if q_lower in ("sync", "all", "update", "now"):
        items.append(
            {
                "title": "🔄 Sync All Marked Scripts Now",
                "subtitle": f"Sync {len(source['presets_map'])} saved presets into marked Draw Things scripts",
                "arg": json.dumps({"action": "sync_all"}),
                "icon": _icon(),
            }
        )

    for s in scripts:
        if q_lower in s["name"].lower():
            items.append(_script_item(s))

    for entry in source["entries"]:
        summary = format_preset_summary(entry)
        if q_lower in f"{entry['name']} {summary}".lower():
            items.append(_preset_item(entry))

    if not items:
        items.append(
            {
                "title": f"No presets or scripts matching '{raw_query}'",
                "subtitle": "Try 'dt:sync scripts', 'dt:sync presets', or 'dt:sync paths'",
                "valid": False,
                "icon": _icon(),
            }
        )

    items.append(_back_item())
    return items


def build_items(raw_query: str = "") -> List[dict]:
    """Build Alfred Script Filter items for a given query string."""
    config = load_config()
    configs_path = get_custom_configs_path(config)
    scripts_dir = get_drawthings_scripts_dir(config)
    source = inspect_presets_source(configs_path)
    scripts = discover_scripts(scripts_dir, presets_map=source["presets_map"])
    watcher = get_launchagent_status()
    state = load_sync_state()

    query = raw_query.strip()
    if not query:
        return _build_dashboard(configs_path, scripts_dir, source, scripts, watcher, state)

    parts = query.split(maxsplit=1)
    cmd = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""

    if cmd in ("scripts", "script"):
        return _build_scripts_view(scripts, scripts_dir, rest)
    if cmd in ("presets", "preset"):
        return _build_presets_view(source, configs_path, rest)
    if cmd in ("paths", "path"):
        return _build_paths_view(configs_path, scripts_dir, source, scripts, watcher, rest)

    return _build_quick_search(source, scripts, query)


def main():
    raw_query = sys.argv[1] if len(sys.argv) > 1 else ""
    alfred_output(build_items(raw_query))


if __name__ == "__main__":
    main()
