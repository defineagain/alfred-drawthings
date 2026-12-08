#!/usr/bin/env python3
"""
Alfred Script Filter to browse, search, switch, save, and import Shoot Types (Configuration Sets).
Keyword: dt:shoot, dt:shoots, dt:preset
"""

import sys
import os
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import load_config, alfred_output
from shoots import get_all_shoots, get_active_shoot, load_custom_shoots


def main():
    config = load_config()
    active_shoot = get_active_shoot()
    active_id = active_shoot.get("id", "bath_georgian")

    raw_query = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    query_lower = raw_query.lower()

    items = []

    # -------------------------------------------------------------------------
    # Mode 1: Save Current Settings as New Shoot Type (dt:shoot save <name>)
    # -------------------------------------------------------------------------
    if query_lower.startswith("save ") or query_lower == "save":
        shoot_name = raw_query[5:].strip() if len(raw_query) > 5 else "My Custom Shoot"
        cur_model = config.get("default_model", "model")
        cur_lora = config.get("default_lora", "none")
        cur_res = f"{config.get('default_width', 1024)}x{config.get('default_height', 1024)}"
        cur_steps = config.get("default_steps", 8)

        items.append({
            "title": f"💾 Save Current Settings as '{shoot_name}'",
            "subtitle": f"Bundle: {cur_model} | LoRA: {cur_lora} | {cur_res} | {cur_steps} steps | Press Enter to save",
            "arg": json.dumps({"action": "save_shoot", "name": shoot_name}),
            "autocomplete": f"save {shoot_name}",
            "icon": {"path": "icon.png"}
        })
        alfred_output(items)
        return

    # -------------------------------------------------------------------------
    # Mode 2: Import Draw Things Configuration Set (dt:shoot import <json>)
    # -------------------------------------------------------------------------
    if query_lower.startswith("import ") or query_lower == "import":
        json_input = raw_query[7:].strip() if len(raw_query) > 7 else ""
        if json_input:
            items.append({
                "title": "📥 Import Draw Things Configuration from JSON",
                "subtitle": f"Press Enter to parse and create new Shoot Type from provided JSON",
                "arg": json.dumps({"action": "import_shoot", "json_data": json_input}),
                "autocomplete": f"import {json_input}",
                "icon": {"path": "icon.png"}
            })
        else:
            items.append({
                "title": "📥 Import Draw Things Configuration from Clipboard",
                "subtitle": "Press Enter to import JSON configuration currently on system clipboard",
                "arg": json.dumps({"action": "import_shoot_clipboard"}),
                "autocomplete": "import ",
                "icon": {"path": "icon.png"}
            })
        alfred_output(items)
        return

    # -------------------------------------------------------------------------
    # Mode 3: Delete Custom Shoot Type (dt:shoot delete <id>)
    # -------------------------------------------------------------------------
    if query_lower.startswith("delete ") or query_lower.startswith("del "):
        del_target = raw_query.split(maxsplit=1)[1].strip() if len(raw_query.split()) > 1 else ""
        custom_shoots = load_custom_shoots()

        if not custom_shoots:
            items.append({
                "title": "No custom shoot types to delete",
                "subtitle": "Built-in curated shoot types are protected and cannot be deleted.",
                "valid": False,
                "icon": {"path": "icon.png"}
            })
        else:
            for s in custom_shoots:
                if del_target and (del_target.lower() not in s["id"].lower() and del_target.lower() not in s["name"].lower()):
                    continue
                items.append({
                    "title": f"🗑️ Delete Shoot: '{s['name']}'",
                    "subtitle": f"ID: {s['id']} | Press Enter to permanently delete this custom shoot",
                    "arg": json.dumps({"action": "delete_shoot", "shoot_id": s["id"]}),
                    "autocomplete": f"delete {s['id']}",
                    "icon": {"path": "icon.png"}
                })
        alfred_output(items)
        return

    # -------------------------------------------------------------------------
    # Mode 4: Export Shoot Configuration (dt:shoot export)
    # -------------------------------------------------------------------------
    if query_lower == "export":
        items.append({
            "title": f"📋 Copy Active Shoot '{active_shoot['name']}' to Clipboard",
            "subtitle": "Exports complete Draw Things CLI JSON configuration to macOS clipboard",
            "arg": json.dumps({"action": "export_shoot", "shoot_id": active_id}),
            "icon": {"path": "icon.png"}
        })
        alfred_output(items)
        return

    # -------------------------------------------------------------------------
    # Mode 5: Sync Draw Things Presets into CLI Shoot Types (dt:shoot sync)
    # -------------------------------------------------------------------------
    if query_lower == "sync":
        items.append({
            "title": "🔄 Sync Draw Things Presets into CLI Shoots",
            "subtitle": "Reads Draw Things custom_configs.json and updates CLI Shoot Types + marked .js scripts",
            "arg": json.dumps({"action": "sync_shoots"}),
            "icon": {"path": "icon.png"}
        })
        alfred_output(items)
        return

    # -------------------------------------------------------------------------
    # Main Shoot Types Browser List
    # -------------------------------------------------------------------------
    shoots = get_all_shoots()

    # Search filter
    filtered_shoots = []
    for s in shoots:
        if raw_query:
            match = (
                query_lower in s["name"].lower()
                or query_lower in s["id"].lower()
                or query_lower in s.get("category", "").lower()
                or query_lower in s.get("description", "").lower()
                or query_lower in s.get("model", "").lower()
            )
            if not match:
                continue
        filtered_shoots.append(s)

    for s in filtered_shoots:
        is_active = (s["id"] == active_id)
        active_prefix = "★ [ACTIVE] " if is_active else ""

        loras_list = s.get("loras") or []
        if len(loras_list) > 1:
            lora_str = f"{len(loras_list)} LoRAs ({loras_list[0].get('file', '')}, ...)"
        elif s.get("lora") and s["lora"] != "none":
            lora_str = f"{s['lora']} ({s['lora_weight']})"
        else:
            lora_str = "No LoRA"
        refine_str = s.get("refine_mode", "unified").capitalize() if s.get("auto_refine") == "true" else "Off"
        category_tag = f"[{s.get('category', 'Shoot')}] " if s.get("category") else ""

        title = f"{active_prefix}🎬 {s['name']}"
        subtitle = f"{active_prefix}{category_tag}{s['model']} | {lora_str} | {s['width']}x{s['height']} | {s['steps']} steps | Refine: {refine_str}"

        item = {
            "title": title,
            "subtitle": subtitle,
            "arg": json.dumps({"action": "set_shoot", "shoot_id": s["id"], "name": s["name"]}),
            "autocomplete": s["name"],
            "icon": {"path": "icon.png"},
            "mods": {
                "cmd": {
                    "valid": True,
                    "arg": json.dumps({"action": "export_shoot", "shoot_id": s["id"]}),
                    "subtitle": f"📋 [Cmd+Enter]: Copy '{s['name']}' Draw Things JSON configuration to clipboard"
                }
            }
        }

        if is_active:
            items.insert(0, item)
        else:
            items.append(item)

    # If no filter active or empty search, append management action shortcuts at bottom
    if not raw_query:
        items.append({
            "title": "🔄 Sync Draw Things Presets into CLI Shoots",
            "subtitle": "Import/refresh all Draw Things custom_configs.json presets for CLI generation",
            "arg": json.dumps({"action": "sync_shoots"}),
            "icon": {"path": "icon.png"}
        })
        items.append({
            "title": "💾 Save Current Configuration as New Shoot Type",
            "subtitle": "Type 'dt:shoot save <name>' to store current settings as a reusable shoot preset",
            "autocomplete": "save ",
            "valid": False,
            "icon": {"path": "icon.png"}
        })
        items.append({
            "title": "📥 Import Draw Things Configuration Set (JSON / Clipboard)",
            "subtitle": "Type 'dt:shoot import' or paste JSON to import a Draw Things configuration set",
            "autocomplete": "import ",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    if not items:
        items.append({
            "title": f"No Shoot Types matching '{raw_query}'",
            "subtitle": "Type 'save <name>' to create a new shoot type with these settings",
            "autocomplete": f"save {raw_query}",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    alfred_output(items)


if __name__ == "__main__":
    main()
