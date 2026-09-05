#!/usr/bin/env python3
"""
List installed Draw Things LoRAs for Alfred Script Filter.
Allows searching downloaded LoRA files and selecting one as active default.
"""

import os
import sys
import json
import re
from pathlib import Path
from helpers import load_config, get_drawthings_models_dir, alfred_output


def format_lora_title(filename: str) -> str:
    """Format a raw LoRA filename into a human-readable title."""
    clean = filename.replace(".ckpt", "").replace(".safetensors", "")
    clean = re.sub(r"_+", " ", clean)
    clean = clean.replace("lora", "").replace("f16", "").replace("bf16", "").strip()
    words = [w.capitalize() for w in clean.split()]
    title = " ".join(words)
    return title or filename


def discover_loras() -> list:
    """Scan Draw Things models directory and custom_lora.json for LoRA checkpoints."""
    models_dir = get_drawthings_models_dir()
    loras = []
    seen_files = set()

    # 1. Read custom_lora.json if present
    custom_lora_path = models_dir / "custom_lora.json"
    if custom_lora_path.exists():
        try:
            with open(custom_lora_path, "r", encoding="utf-8") as f:
                custom_data = json.load(f)
                for item in custom_data:
                    file_name = item.get("file", "")
                    if file_name and file_name not in seen_files:
                        name = item.get("name") or format_lora_title(file_name)
                        loras.append({
                            "file": file_name,
                            "name": name,
                            "version": item.get("version", "custom"),
                            "source": "custom_lora.json"
                        })
                        seen_files.add(file_name)
        except Exception:
            pass

    # 2. Scan directory files matching *lora*
    if models_dir.exists():
        try:
            for p in models_dir.glob("*"):
                name_str = p.name.lower()
                if ("lora" in name_str) and p.suffix in (".ckpt", ".safetensors", ".pt") and p.name not in seen_files:
                    loras.append({
                        "file": p.name,
                        "name": format_lora_title(p.name),
                        "version": "local",
                        "source": "Models directory"
                    })
                    seen_files.add(p.name)
        except Exception:
            pass

    # Sort alphabetically by name
    loras.sort(key=lambda x: x["name"].lower())
    return loras


def main():
    config = load_config()
    current_lora = config.get("default_lora", "none")
    current_weight = config.get("default_lora_weight", 1.0)

    query = sys.argv[1].strip().lower() if len(sys.argv) > 1 else ""

    discovered = discover_loras()

    items = []

    # Option 0: Disable LoRA
    is_none_active = (current_lora == "none" or not current_lora)
    none_prefix = "★ [ACTIVE] " if is_none_active else ""
    none_item = {
        "title": f"{none_prefix}🚫 None (Disable LoRA)",
        "subtitle": f"{none_prefix}Do not apply any LoRA during generation",
        "arg": json.dumps({"action": "set_lora", "file": "none", "name": "None"}),
        "autocomplete": "none",
        "variables": {
            "action": "set_lora",
            "lora_file": "none",
            "lora_name": "None"
        },
        "icon": {"path": "icon.png"}
    }

    if not query or "none" in query or "disable" in query or "off" in query:
        items.append(none_item)

    for lora in discovered:
        # Search filter
        if query:
            match = (query in lora["file"].lower() or query in lora["name"].lower())
            if not match:
                continue

        is_active = (lora["file"] == current_lora or lora["name"] == current_lora)
        active_prefix = "★ [ACTIVE] " if is_active else ""

        title = f"{active_prefix}✨ {lora['name']}"
        subtitle = f"{active_prefix}File: {lora['file']} | Default Weight: {current_weight if is_active else 1.0} | Press Enter to set as default"

        item = {
            "title": title,
            "subtitle": subtitle,
            "arg": json.dumps({"action": "set_lora", "file": lora["file"], "name": lora["name"]}),
            "autocomplete": lora["name"],
            "variables": {
                "action": "set_lora",
                "lora_file": lora["file"],
                "lora_name": lora["name"]
            },
            "icon": {"path": "icon.png"}
        }

        if is_active:
            # Insert active LoRA right after "None"
            items.insert(1 if none_item in items else 0, item)
        else:
            items.append(item)

    if not items:
        items.append({
            "title": f"No LoRAs found matching '{query}'",
            "subtitle": "No matching .ckpt files in Draw Things Models directory.",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    alfred_output(items)


if __name__ == "__main__":
    main()
