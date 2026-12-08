#!/usr/bin/env python3
"""
Alfred Script Filter to view and change Draw Things workflow settings via Drill-Down Menus.
Keyword: dt:config or dt:set

Version 2.0 Taxonomy:
  1. 🎬 Active Shoot Type (Browse, switch, save, and import configuration sets)
  2. 🎨 Base Model Selection (Direct inline picker & search)
  3. ✨ LoRA Style Selection (Direct inline picker, LoRA weight & search)
  4. 🧠 Prompt Refinement & LLM Engine (Auto-Refine toggle, Engine Mode cycle, LLM model)
  5. ⚡ Sampling & Image Dimensions (Steps, 1024x1024 Resolution, CFG scale)
  6. ⚙️ Output & System Settings (Cloud mode, Auto-Open Preview, Copy Clipboard, Output folder, CLI path)
"""

import sys
import os
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import load_config, alfred_output, find_cli_path
from list_models import parse_models_list
from list_loras import discover_loras
from shoots import get_all_shoots, get_active_shoot


MODE_LABELS = {
    "unified": "🧠 Visionary Artist + ENI Shoot Bible (Unified Master)",
    "visionary": "🎨 Visionary Artist Engine Only",
    "eni_bible": "📷 ENI Shoot Bible Engine Only",
}

NEXT_MODE = {
    "unified": "visionary",
    "visionary": "eni_bible",
    "eni_bible": "unified",
}


def main():
    config = load_config()
    query = sys.argv[1].strip() if len(sys.argv) > 1 else ""

    parts = query.split(maxsplit=1)
    category_raw = parts[0].lower() if parts else ""
    value_filter = parts[1].strip() if len(parts) > 1 else ""

    active_shoot = get_active_shoot()
    active_shoot_name = active_shoot.get("name", "Bath Georgian Editorial")

    model_cur = config.get("default_model", "z_image_turbo_1.0_q8p.ckpt")
    lora_cur = config.get("default_lora", "mystic_z_lora_f16.ckpt")
    lora_w_cur = config.get("default_lora_weight", 1.0)
    steps_cur = config.get("default_steps", 8)
    width_cur = config.get("default_width", 1024)
    height_cur = config.get("default_height", 1024)
    cfg_cur = config.get("default_cfg", 1.0)
    out_cur = config.get("output_dir", "~/Pictures/DrawThings")
    cloud_cur = str(config.get("cloud_compute", "false")).lower() in ("true", "1", "yes")
    refine_cur = str(config.get("auto_refine", "false")).lower() in ("true", "1", "yes")
    refine_mode = config.get("refine_mode", "unified").lower()
    llm_cur = config.get("llm_model", "llama3:latest")
    open_cur = str(config.get("open_after", "true")).lower() in ("true", "1", "yes")
    copy_cur = str(config.get("copy_to_clipboard", "false")).lower() in ("true", "1", "yes")
    cli_cur = config.get("cli_path") or find_cli_path()

    items = []

    # -------------------------------------------------------------------------
    # Direct Key-Value Assignment Mode (e.g. dt:config steps 20, dt:config shoot krea)
    # -------------------------------------------------------------------------
    if category_raw and value_filter:
        alias_map = {
            "shoot": ("active_shoot", "Active Shoot Type", "🎬"),
            "shoots": ("active_shoot", "Active Shoot Type", "🎬"),
            "preset": ("active_shoot", "Active Shoot Type", "🎬"),
            "steps": ("default_steps", "Sampling Steps", "⚡"),
            "width": ("default_width", "Width", "📐"),
            "height": ("default_height", "Height", "📐"),
            "cfg": ("default_cfg", "CFG Guidance Scale", "🎚️"),
            "weight": ("default_lora_weight", "LoRA Weight", "⚖️"),
            "model": ("default_model", "Default Model", "🎨"),
            "lora": ("default_lora", "Default LoRA", "✨"),
            "refine": ("auto_refine", "Auto-Refine (LLM)", "🧠"),
            "mode": ("refine_mode", "Refinement Engine Mode", "🎭"),
            "engine": ("refine_mode", "Refinement Engine Mode", "🎭"),
            "cloud": ("cloud_compute", "Cloud Compute Mode", "☁️"),
            "open": ("open_after", "Auto-Open Image", "🖼️"),
            "copy": ("copy_to_clipboard", "Copy to Clipboard", "📋"),
            "output": ("output_dir", "Output Directory", "📁"),
            "llm": ("llm_model", "LLM Model", "🤖"),
            "cli": ("cli_path", "CLI Binary Path", "⚙️"),
        }

        resolved_key, label, icon_prefix = alias_map.get(category_raw, (category_raw, category_raw.capitalize(), "⚙️"))

        if resolved_key == "active_shoot":
            arg_payload = json.dumps({"action": "set_shoot", "shoot_id": value_filter})
        else:
            arg_payload = json.dumps({"action": "set_key", "key": resolved_key, "value": value_filter})

        items.append({
            "title": f"{icon_prefix} Set {label} to '{value_filter}'",
            "subtitle": f"Press Enter to update {resolved_key} to '{value_filter}'",
            "arg": arg_payload,
            "autocomplete": f"{category_raw} {value_filter}",
            "icon": {"path": "icon.png"}
        })
        alfred_output(items)
        return

    # -------------------------------------------------------------------------
    # Top-Level Categories Menu (Drill-Down Mode)
    # -------------------------------------------------------------------------
    if not category_raw:
        lora_disp = lora_cur if lora_cur != "none" else "None"
        items.append({
            "title": f"🎬 1. Active Shoot Type: {active_shoot_name}",
            "subtitle": f"Preset: {active_shoot.get('category', 'Shoot')} | {model_cur} | LoRA: {lora_disp} | {width_cur}x{height_cur} | {steps_cur} steps",
            "autocomplete": "shoot",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": f"🎨 2. Base Model Selection: {model_cur}",
            "subtitle": "Press Enter or Tab to browse, search, and pick active base model",
            "autocomplete": "model",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": f"✨ 3. LoRA Style Selection: {lora_disp} (Weight: {lora_w_cur})",
            "subtitle": "Press Enter or Tab to browse LoRAs, adjust weight, or disable LoRA",
            "autocomplete": "lora",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

        refine_status = "Enabled" if refine_cur else "Disabled"
        mode_label_short = MODE_LABELS.get(refine_mode, "Unified Master")
        items.append({
            "title": "🧠 4. Prompt Refinement & LLM Engine",
            "subtitle": f"Auto-Refine: {refine_status} | Mode: {mode_label_short} | Model: {llm_cur}",
            "autocomplete": "refine",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": "⚡ 5. Sampling & Image Dimensions",
            "subtitle": f"Steps: {steps_cur} | Resolution: {width_cur}x{height_cur} | CFG: {cfg_cur}",
            "autocomplete": "sampling",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

        cloud_status = "Cloud Compute" if cloud_cur else "Local GPU"
        open_status = "ON" if open_cur else "OFF"
        copy_status = "ON" if copy_cur else "OFF"
        items.append({
            "title": "⚙️ 6. Output & System Settings",
            "subtitle": f"Mode: {cloud_status} | Auto-Open: {open_status} | Copy Clipboard: {copy_status} | Output: {out_cur}",
            "autocomplete": "settings",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

        try:
            from preset_sync import (
                get_custom_configs_path,
                get_drawthings_scripts_dir,
                get_launchagent_status,
                inspect_presets_source,
            )

            sync_configs = get_custom_configs_path(config)
            sync_scripts = get_drawthings_scripts_dir(config)
            sync_source = inspect_presets_source(sync_configs)
            watcher_status = get_launchagent_status()
            watcher_label = "ON" if watcher_status.get("installed") else "OFF"
            preset_cnt = len(sync_source.get("presets_map", {}))
            sync_state_str = f"{preset_cnt} presets" if sync_source.get("valid") else "custom_configs.json not found"
            items.append({
                "title": "🔄 7. Draw Things Script Presets Sync (use keyword: dt:sync)",
                "subtitle": f"{sync_state_str} | Auto-Sync Watcher: {watcher_label} | Scripts: {sync_scripts}",
                "valid": False,
                "icon": {"path": "icon.png"}
            })
        except Exception:
            items.append({
                "title": "🔄 7. Draw Things Script Presets Sync (use keyword: dt:sync)",
                "subtitle": "Type 'dt:sync' in Alfred to sync saved Draw Things presets into .js scripts",
                "valid": False,
                "icon": {"path": "icon.png"}
            })

        alfred_output(items)
        return

    # -------------------------------------------------------------------------
    # Sub-Menu 1: Shoot Types (Browse, Switch, Save, Import)
    # -------------------------------------------------------------------------
    if any(k in category_raw for k in ("shoot", "shoots", "preset", "presets", "1")):
        filter_str = category_raw.replace("shoot", "").replace("shoots", "").replace("preset", "").replace("presets", "").replace("1", "").strip()

        # Save Action
        items.append({
            "title": "💾 Save Current Configuration as New Shoot Type",
            "subtitle": "Type 'dt:config shoot save <name>' to store current settings as a shoot preset",
            "autocomplete": "shoot save ",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

        # Import Action
        items.append({
            "title": "📥 Import Draw Things Configuration (JSON / Clipboard)",
            "subtitle": "Type 'dt:config shoot import' to load a Draw Things configuration set",
            "autocomplete": "shoot import ",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

        shoots = get_all_shoots()
        for s in shoots:
            if filter_str and (filter_str not in s["id"].lower() and filter_str not in s["name"].lower() and filter_str not in s.get("category", "").lower()):
                continue

            is_active = (s["id"] == active_shoot.get("id"))
            active_prefix = "★ [ACTIVE] " if is_active else ""

            lora_str = f"{s['lora']} ({s['lora_weight']})" if s.get("lora") and s["lora"] != "none" else "No LoRA"
            refine_str = s.get("refine_mode", "unified").capitalize() if s.get("auto_refine") == "true" else "Off"
            cat_str = f"[{s.get('category', 'Shoot')}] " if s.get("category") else ""

            items.append({
                "title": f"{active_prefix}🎬 {s['name']}",
                "subtitle": f"{active_prefix}{cat_str}{s['model']} | {lora_str} | {s['width']}x{s['height']} | {s['steps']} steps | Refine: {refine_str}",
                "arg": json.dumps({"action": "set_shoot", "shoot_id": s["id"], "name": s["name"]}),
                "autocomplete": f"shoot {s['name']}",
                "icon": {"path": "icon.png"}
            })

        items.append({
            "title": "⬅️ Back to Main Menu",
            "subtitle": "Press Tab to return to main configuration menu",
            "autocomplete": "",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    # -------------------------------------------------------------------------
    # Sub-Menu 2: Base Model Selection (Inline Searchable Model Picker)
    # -------------------------------------------------------------------------
    elif any(k in category_raw for k in ("model", "base", "2")):
        filter_str = category_raw.replace("model", "").replace("base", "").replace("2", "").strip()
        models = parse_models_list(cli_cur, downloaded_only=True)
        if not models:
            models = parse_models_list(cli_cur, downloaded_only=False)

        for m in models:
            if filter_str and (filter_str not in m["id"].lower() and filter_str not in m["name"].lower()):
                continue

            is_active = (m["id"] == model_cur or m["name"] == model_cur)
            active_prefix = "★ [ACTIVE] " if is_active else ""

            subtitle = f"{active_prefix}ID: {m['id']} | Source: {m['source']} | Downloaded: {m['downloaded']}"
            item = {
                "title": f"{active_prefix}🎨 {m['name']}",
                "subtitle": subtitle,
                "arg": json.dumps({"action": "set_model", "value": m["id"], "name": m["name"]}),
                "autocomplete": f"model {m['name']}",
                "icon": {"path": "icon.png"}
            }

            if is_active:
                items.insert(0, item)
            else:
                items.append(item)

        items.append({
            "title": "⬅️ Back to Main Menu",
            "subtitle": "Press Tab to return to main configuration menu",
            "autocomplete": "",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    # -------------------------------------------------------------------------
    # Sub-Menu 3: LoRA Style Selection (Inline Searchable LoRA Picker & Weight)
    # -------------------------------------------------------------------------
    elif any(k in category_raw for k in ("lora", "style", "weight", "3")):
        filter_str = category_raw.replace("lora", "").replace("style", "").replace("weight", "").replace("3", "").strip()

        # LoRA Weight Option
        items.append({
            "title": f"⚖️ LoRA Intensity Weight: {lora_w_cur}",
            "subtitle": f"Current: {lora_w_cur} | Type 'dt:config weight <value>' to change scale (e.g. 0.8)",
            "arg": json.dumps({"action": "set_key", "key": "default_lora_weight", "value": str(lora_w_cur)}),
            "autocomplete": "weight ",
            "icon": {"path": "icon.png"}
        })

        # Disable LoRA Option
        is_none_active = (lora_cur == "none" or not lora_cur)
        none_prefix = "★ [ACTIVE] " if is_none_active else ""
        items.append({
            "title": f"{none_prefix}🚫 None (Disable LoRA)",
            "subtitle": f"{none_prefix}Do not apply any LoRA during image generation",
            "arg": json.dumps({"action": "set_lora", "file": "none", "name": "None"}),
            "autocomplete": "lora none",
            "icon": {"path": "icon.png"}
        })

        loras = discover_loras()
        for lora in loras:
            if filter_str and (filter_str not in lora["file"].lower() and filter_str not in lora["name"].lower()):
                continue

            is_active = (lora["file"] == lora_cur or lora["name"] == lora_cur)
            active_prefix = "★ [ACTIVE] " if is_active else ""

            items.append({
                "title": f"{active_prefix}✨ {lora['name']}",
                "subtitle": f"{active_prefix}File: {lora['file']} | Version: {lora.get('version', 'custom')} | Press Enter to activate",
                "arg": json.dumps({"action": "set_lora", "file": lora["file"], "name": lora["name"]}),
                "autocomplete": f"lora {lora['name']}",
                "icon": {"path": "icon.png"}
            })

        items.append({
            "title": "⬅️ Back to Main Menu",
            "subtitle": "Press Tab to return to main configuration menu",
            "autocomplete": "",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    # -------------------------------------------------------------------------
    # Sub-Menu 4: Prompt Refinement & LLM Engine
    # -------------------------------------------------------------------------
    elif any(k in category_raw for k in ("refine", "llm", "mode", "engine", "prompt", "4")):
        refine_next = "false" if refine_cur else "true"
        items.append({
            "title": f"🧠 Auto-Refine Prompts: {'Enabled' if refine_cur else 'Disabled'}",
            "subtitle": f"Press Enter to toggle to '{'Disabled' if refine_cur else 'Enabled'}'",
            "arg": json.dumps({"action": "set_key", "key": "auto_refine", "value": refine_next}),
            "autocomplete": "refine",
            "icon": {"path": "icon.png"}
        })

        curr_label = MODE_LABELS.get(refine_mode, MODE_LABELS["unified"])
        next_mode = NEXT_MODE.get(refine_mode, "unified")
        next_label = MODE_LABELS[next_mode]

        items.append({
            "title": f"🎭 Refinement Engine: {curr_label}",
            "subtitle": f"Press Enter to cycle mode to '{next_label}'",
            "arg": json.dumps({"action": "set_key", "key": "refine_mode", "value": next_mode}),
            "autocomplete": "mode",
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": f"🤖 LLM Model: {llm_cur}",
            "subtitle": f"Current: {llm_cur} | Ollama / Local LLM model (Type 'dt:config llm <name>')",
            "arg": json.dumps({"action": "set_key", "key": "llm_model", "value": llm_cur}),
            "autocomplete": "llm ",
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": "⬅️ Back to Main Menu",
            "subtitle": "Press Tab to return to main configuration menu",
            "autocomplete": "",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    # -------------------------------------------------------------------------
    # Sub-Menu 5: Sampling & Image Dimensions
    # -------------------------------------------------------------------------
    elif any(k in category_raw for k in ("sampling", "steps", "width", "height", "cfg", "size", "5")):
        items.append({
            "title": f"⚡ Sampling Steps: {steps_cur}",
            "subtitle": f"Current: {steps_cur} | Number of diffusion steps (Type 'dt:config steps <value>')",
            "arg": json.dumps({"action": "set_key", "key": "default_steps", "value": str(steps_cur)}),
            "autocomplete": "steps ",
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": f"📐 Width: {width_cur}px",
            "subtitle": f"Current: {width_cur} | Output width in pixels (Type 'dt:config width <value>')",
            "arg": json.dumps({"action": "set_key", "key": "default_width", "value": str(width_cur)}),
            "autocomplete": "width ",
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": f"📐 Height: {height_cur}px",
            "subtitle": f"Current: {height_cur} | Output height in pixels (Type 'dt:config height <value>')",
            "arg": json.dumps({"action": "set_key", "key": "default_height", "value": str(height_cur)}),
            "autocomplete": "height ",
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": f"🎚️ CFG Guidance Scale: {cfg_cur}",
            "subtitle": f"Current: {cfg_cur} | Prompt adherence scale (Type 'dt:config cfg <value>')",
            "arg": json.dumps({"action": "set_key", "key": "default_cfg", "value": str(cfg_cur)}),
            "autocomplete": "cfg ",
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": "⬅️ Back to Main Menu",
            "subtitle": "Press Tab to return to main configuration menu",
            "autocomplete": "",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    # -------------------------------------------------------------------------
    # Sub-Menu 6: Output & System Settings
    # -------------------------------------------------------------------------
    elif any(k in category_raw for k in ("settings", "execution", "cloud", "open", "copy", "paths", "output", "cli", "6")):
        cloud_next = "false" if cloud_cur else "true"
        items.append({
            "title": f"☁️ Cloud Compute Mode: {'Enabled' if cloud_cur else 'Disabled (Local GPU)'}",
            "subtitle": f"Press Enter to toggle to '{'Local GPU' if cloud_cur else 'Cloud Compute'}'",
            "arg": json.dumps({"action": "set_key", "key": "cloud_compute", "value": cloud_next}),
            "autocomplete": "cloud",
            "icon": {"path": "icon.png"}
        })

        open_next = "false" if open_cur else "true"
        items.append({
            "title": f"🖼️ Auto-Open Image: {'Enabled' if open_cur else 'Disabled'}",
            "subtitle": f"Press Enter to toggle to '{'Disabled' if open_cur else 'Enabled'}' (Opens in Preview)",
            "arg": json.dumps({"action": "set_key", "key": "open_after", "value": open_next}),
            "autocomplete": "open",
            "icon": {"path": "icon.png"}
        })

        copy_next = "false" if copy_cur else "true"
        items.append({
            "title": f"📋 Copy to Clipboard: {'Enabled' if copy_cur else 'Disabled'}",
            "subtitle": f"Press Enter to toggle to '{'Disabled' if copy_cur else 'Enabled'}' (Copies PNG to clipboard)",
            "arg": json.dumps({"action": "set_key", "key": "copy_to_clipboard", "value": copy_next}),
            "autocomplete": "copy",
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": f"📁 Output Directory: {out_cur}",
            "subtitle": f"Current: {out_cur} | Folder where generated PNGs are saved (Type 'dt:config output <path>')",
            "arg": json.dumps({"action": "set_key", "key": "output_dir", "value": out_cur}),
            "autocomplete": "output ",
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": f"⚙️ CLI Binary Path: {cli_cur}",
            "subtitle": f"Current: {cli_cur} | Path to draw-things-cli (Type 'dt:config cli <path>')",
            "arg": json.dumps({"action": "set_key", "key": "cli_path", "value": cli_cur}),
            "autocomplete": "cli ",
            "icon": {"path": "icon.png"}
        })

        items.append({
            "title": "⬅️ Back to Main Menu",
            "subtitle": "Press Tab to return to main configuration menu",
            "autocomplete": "",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    else:
        items.append({
            "title": f"Setting query '{category_raw}'",
            "subtitle": "Press Tab to view configuration categories",
            "autocomplete": "",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    alfred_output(items)


if __name__ == "__main__":
    main()
