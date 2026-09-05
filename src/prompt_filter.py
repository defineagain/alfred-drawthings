#!/usr/bin/env python3
"""
Alfred Script Filter for 'dt <prompt>' and 'dtr <prompt>' commands.
Safely formats JSON for Alfred, handling double quotes, special characters,
showing live previews of generation settings (Shoot Type, Model, LoRA, Steps, Size, CFG, Refinement),
and supporting Alfred Modifier Keys (Cmd+Enter to refine, Shift+Enter for no LoRA, Alt+Enter for Cloud).
"""

import sys
import os
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import load_config, alfred_output
from shoots import get_active_shoot, get_shoot_by_id


def main():
    config = load_config()

    force_refine = False
    args = sys.argv[1:]

    if args and args[0] == "--force-refine":
        force_refine = True
        args = args[1:]

    raw_query = " ".join(args) if args else ""
    query = raw_query.strip()

    active_shoot = get_active_shoot()
    active_shoot_name = active_shoot.get("name", "Bath Georgian Editorial")

    model = config.get("default_model", "z_image_turbo_1.0_q8p.ckpt")
    lora = config.get("default_lora", "mystic_z_lora_f16.ckpt")
    lora_weight = config.get("default_lora_weight", 1.0)
    steps = config.get("default_steps", 8)
    width = config.get("default_width", 1024)
    height = config.get("default_height", 1024)
    cfg = config.get("default_cfg", 1.0)
    auto_refine = str(config.get("auto_refine", "false")).lower() in ("true", "1", "yes")
    cloud = str(config.get("cloud_compute", "false")).lower() in ("true", "1", "yes")

    if force_refine:
        auto_refine = True

    mode_str = "Cloud" if cloud else "Local GPU"
    items = []

    lora_preview = "None"
    if lora and lora.lower() != "none":
        short_lora = lora.replace(".ckpt", "").replace(".safetensors", "")
        if "mystic" in short_lora.lower():
            short_lora = "Mystic"
        lora_preview = f"{short_lora} ({lora_weight})"

    refine_preview = "🧠 Refine: ON" if auto_refine else "Refine: OFF"

    if not query:
        items.append({
            "title": f"Draw Things Image Generator [🎬 {active_shoot_name}]",
            "subtitle": f"Type prompt | Model: {model} | LoRA: {lora_preview} | {refine_preview} | {steps} steps | {width}x{height}",
            "valid": False,
            "icon": {"path": "icon.png"}
        })
        items.append({
            "title": "dt:shoot",
            "subtitle": f"Switch Shoot Type / Presets (Active: {active_shoot_name})",
            "autocomplete": "dt:shoot",
            "valid": False,
            "icon": {"path": "icon.png"}
        })
        items.append({
            "title": "dtr <prompt>",
            "subtitle": "Refine prompt with Visionary + ENI Shoot Bible LLM then generate image",
            "autocomplete": "dtr ",
            "valid": False,
            "icon": {"path": "icon.png"}
        })
        items.append({
            "title": "dt:models",
            "subtitle": "Browse and set default Draw Things base model",
            "autocomplete": "dt:models",
            "valid": False,
            "icon": {"path": "icon.png"}
        })
        items.append({
            "title": "dt:loras",
            "subtitle": "Browse and set active LoRA (Mystic, Bloom, Realism, etc.)",
            "autocomplete": "dt:loras",
            "valid": False,
            "icon": {"path": "icon.png"}
        })
        items.append({
            "title": "dt:config",
            "subtitle": "View and edit workflow settings (Shoot types, steps, size, output folder)",
            "autocomplete": "dt:config",
            "valid": False,
            "icon": {"path": "icon.png"}
        })
    else:
        # Live dynamic preview calculation for inline flags
        preview_shoot = active_shoot_name
        preview_steps = steps
        preview_width = width
        preview_height = height
        preview_model = model
        preview_lora = lora
        preview_weight = lora_weight
        preview_refine = auto_refine
        preview_cloud = cloud

        tokens = query.split()
        i = 0
        while i < len(tokens):
            if tokens[i] in ("--shoot", "-s", "--preset") and i + 1 < len(tokens):
                shoot_override = get_shoot_by_id(tokens[i + 1])
                preview_shoot = shoot_override.get("name", tokens[i + 1])
                preview_model = shoot_override.get("model", preview_model)
                preview_lora = shoot_override.get("lora", preview_lora)
                preview_weight = shoot_override.get("lora_weight", preview_weight)
                preview_width = shoot_override.get("width", preview_width)
                preview_height = shoot_override.get("height", preview_height)
                preview_steps = shoot_override.get("steps", preview_steps)
                preview_refine = shoot_override.get("auto_refine") == "true"
                i += 2
            elif tokens[i] in ("-m", "--model") and i + 1 < len(tokens):
                preview_model = tokens[i + 1]
                i += 2
            elif tokens[i] == "--lora" and i + 1 < len(tokens):
                preview_lora = tokens[i + 1]
                i += 2
            elif tokens[i] in ("--lora-weight", "--weight") and i + 1 < len(tokens):
                try:
                    preview_weight = float(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
            elif tokens[i] in ("--no-lora", "--disable-lora"):
                preview_lora = "none"
                i += 1
            elif tokens[i] in ("--refine", "-r"):
                preview_refine = True
                i += 1
            elif tokens[i] in ("--no-refine", "--raw"):
                preview_refine = False
                i += 1
            elif tokens[i] == "--cloud":
                preview_cloud = True
                i += 1
            elif tokens[i] == "--steps" and i + 1 < len(tokens):
                try:
                    preview_steps = int(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
            elif tokens[i] == "--width" and i + 1 < len(tokens):
                try:
                    preview_width = int(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
            elif tokens[i] == "--height" and i + 1 < len(tokens):
                try:
                    preview_height = int(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
            else:
                i += 1

        lora_str = "None"
        if preview_lora and preview_lora.lower() != "none":
            l_name = preview_lora.replace(".ckpt", "").replace(".safetensors", "")
            if "mystic" in l_name.lower():
                l_name = "Mystic"
            lora_str = f"{l_name} ({preview_weight})"

        refine_str = " | 🧠 Refine: ON" if preview_refine else ""
        cloud_str = "Cloud" if preview_cloud else "Local GPU"
        subtitle = f"[🎬 {preview_shoot}] {preview_model} | {lora_str}{refine_str} | {preview_steps} steps | {preview_width}x{preview_height} | {cloud_str}"

        main_arg = f"{query} --refine" if force_refine and "--refine" not in query else query

        item = {
            "title": f"🎨 Generate: '{query}'",
            "subtitle": subtitle,
            "arg": main_arg,
            "valid": True,
            "icon": {"path": "icon.png"},
            "mods": {
                "cmd": {
                    "valid": True,
                    "arg": f"{query} --refine",
                    "subtitle": f"🧠 [Cmd+Enter]: Refine prompt with Visionary + ENI Shoot Bible LLM & Generate"
                },
                "shift": {
                    "valid": True,
                    "arg": f"{query} --no-lora",
                    "subtitle": f"🚫 [Shift+Enter]: Disable LoRA for this generation"
                },
                "alt": {
                    "valid": True,
                    "arg": f"{query} --cloud",
                    "subtitle": f"☁️ [Alt+Enter]: Generate via Draw Things Cloud Compute"
                }
            }
        }
        items.append(item)

        # Flag suggestions if query ends with --
        if query.endswith("--") or query.endswith(" -"):
            items.append({
                "title": "--shoot bath_georgian",
                "subtitle": "Override shoot type for this generation (e.g. --shoot vogue_portrait)",
                "autocomplete": f"{query}shoot ",
                "valid": False,
                "icon": {"path": "icon.png"}
            })
            items.append({
                "title": "--refine",
                "subtitle": "Enable Visionary + ENI Shoot Bible LLM prompt refinement",
                "autocomplete": f"{query}refine ",
                "valid": False,
                "icon": {"path": "icon.png"}
            })
            items.append({
                "title": "--steps 20",
                "subtitle": "Override sampling steps (e.g. --steps 20)",
                "autocomplete": f"{query}steps ",
                "valid": False,
                "icon": {"path": "icon.png"}
            })
            items.append({
                "title": "--no-lora",
                "subtitle": "Disable LoRA for this prompt",
                "autocomplete": f"{query}no-lora ",
                "valid": False,
                "icon": {"path": "icon.png"}
            })

    alfred_output(items)


if __name__ == "__main__":
    main()
