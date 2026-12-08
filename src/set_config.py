#!/usr/bin/env python3
"""
Action handler script to update configuration settings for Draw Things Alfred Workflow.
Receives JSON payload or key/value arguments from Alfred actions, executes configuration updates,
handles Shoot Type activations, imports, exports, and persists settings to config.json.
"""

import sys
import os
import json
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import save_config, load_config
from shoots import (
    activate_shoot,
    save_current_as_shoot,
    delete_custom_shoot,
    import_shoot_from_json,
    export_shoot_to_json,
    get_shoot_by_id
)
from preset_sync import sync_all_scripts

ALIAS_MAP = {
    "shoot": "active_shoot",
    "shoots": "active_shoot",
    "preset": "active_shoot",
    "steps": "default_steps",
    "width": "default_width",
    "height": "default_height",
    "cfg": "default_cfg",
    "weight": "default_lora_weight",
    "model": "default_model",
    "lora": "default_lora",
    "refine": "auto_refine",
    "mode": "refine_mode",
    "engine": "refine_mode",
    "cloud": "cloud_compute",
    "open": "open_after",
    "copy": "copy_to_clipboard",
    "output": "output_dir",
    "llm": "llm_model",
    "cli": "cli_path",
}


def copy_text_to_clipboard(text: str):
    """Copy string to macOS clipboard via pbcopy."""
    try:
        proc = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
        proc.communicate(input=text.encode("utf-8"))
    except Exception as e:
        sys.stderr.write(f"pbcopy error: {e}\n")


def get_text_from_clipboard() -> str:
    """Read string from macOS clipboard via pbpaste."""
    try:
        res = subprocess.run(["pbpaste"], stdout=subprocess.PIPE, text=True, check=True)
        return res.stdout.strip()
    except Exception as e:
        sys.stderr.write(f"pbpaste error: {e}\n")
        return ""


def main():
    if len(sys.argv) < 2:
        print("Error: No configuration update specified.")
        sys.exit(1)

    raw_arg = sys.argv[1].strip()
    updates = {}
    message = ""

    try:
        data = json.loads(raw_arg)
        action = data.get("action", "")

        # ---------------------------------------------------------------------
        # Shoot Types Actions
        # ---------------------------------------------------------------------
        if action == "set_shoot":
            shoot_id = data.get("shoot_id", "")
            shoot_name = data.get("name") or get_shoot_by_id(shoot_id).get("name", shoot_id)
            activate_shoot(shoot_id)
            message = f"🎬 Activated Shoot Type: '{shoot_name}'"

        elif action == "save_shoot":
            shoot_name = data.get("name", "Custom Shoot")
            new_shoot = save_current_as_shoot(shoot_name)
            message = f"💾 Saved new Shoot Type: '{new_shoot['name']}'"

        elif action == "delete_shoot":
            shoot_id = data.get("shoot_id", "")
            if delete_custom_shoot(shoot_id):
                message = f"🗑️ Deleted custom shoot: '{shoot_id}'"
            else:
                message = f"Cannot delete '{shoot_id}' (built-in shoot types are protected)"

        elif action == "import_shoot":
            json_data = data.get("json_data", "")
            imported = import_shoot_from_json(json_data)
            message = f"📥 Imported Shoot Type: '{imported['name']}' ({imported['model']})"

        elif action == "import_shoot_clipboard":
            clip_text = get_text_from_clipboard()
            if not clip_text:
                message = "Clipboard is empty or contains no JSON."
            else:
                try:
                    imported = import_shoot_from_json(clip_text)
                    message = f"📥 Imported from Clipboard: '{imported['name']}' ({imported['model']})"
                except Exception as e:
                    message = f"Failed to parse JSON from clipboard: {e}"

        elif action == "export_shoot":
            shoot_id = data.get("shoot_id", "")
            json_str = export_shoot_to_json(shoot_id)
            copy_text_to_clipboard(json_str)
            shoot = get_shoot_by_id(shoot_id)
            message = f"📋 Exported '{shoot['name']}' configuration to clipboard!"

        elif action == "sync_shoots":
            res = sync_all_scripts()
            if not res.get("ok"):
                message = f"⚠️ {res.get('error', 'Failed to sync Draw Things presets')}"
            else:
                shoots_info = res.get("shoots_sync") or {}
                total = shoots_info.get("total", 0)
                added = len(shoots_info.get("added", []))
                updated = len(shoots_info.get("updated", []))
                message = f"🔄 Synced {total} Draw Things preset(s) into CLI Shoots ({added} added, {updated} updated)"

        # ---------------------------------------------------------------------
        # Standard Settings Actions
        # ---------------------------------------------------------------------
        elif action == "set_model":
            model_id = data.get("value", "")
            model_name = data.get("name", model_id)
            updates["default_model"] = model_id
            message = f"Default model set to: {model_name}"

        elif action == "set_lora":
            lora_file = data.get("file", "")
            lora_name = data.get("name", lora_file)
            updates["default_lora"] = lora_file
            if lora_file == "none":
                message = "LoRA disabled."
            else:
                message = f"Default LoRA set to: {lora_name}"

        elif action == "set_key":
            key = data.get("key", "")
            val = data.get("value", "")

            if key.lower() in ("active_shoot", "shoot", "preset"):
                activate_shoot(val)
                shoot = get_shoot_by_id(val)
                message = f"🎬 Activated Shoot Type: '{shoot['name']}'"
            else:
                canonical_key = ALIAS_MAP.get(key.lower(), key)
                if canonical_key and val != "":
                    updates[canonical_key] = val
                    message = f"Updated {canonical_key} to {val}"

    except Exception:
        parts = raw_arg.replace("=", " ").split(maxsplit=1)
        if len(parts) >= 2:
            key_raw = parts[0].strip().lower()
            val_raw = parts[1].strip()

            if key_raw in ("shoot", "shoots", "preset"):
                activate_shoot(val_raw)
                shoot = get_shoot_by_id(val_raw)
                message = f"🎬 Activated Shoot Type: '{shoot['name']}'"
            else:
                canonical_key = ALIAS_MAP.get(key_raw, key_raw)
                updates[canonical_key] = val_raw
                message = f"Updated {canonical_key} to {val_raw}"
        else:
            message = f"Invalid setting input: '{raw_arg}'"

    if updates:
        save_config(updates)
        sys.stderr.write(f"Persisted configuration updates: {updates}\n")

    print(message)


if __name__ == "__main__":
    main()
