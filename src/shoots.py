#!/usr/bin/env python3
"""
Shoot Types (Presets & Configuration Sets) Manager for Draw Things Alfred Workflow.
Manages built-in curated shoot types and custom user-imported/saved Draw Things configuration sets.
Persists custom shoot types to ~/.config/drawthings-alfred/shoots.json.
"""

import os
import sys
import json
import re
import tempfile
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import load_config, save_config, CONFIG_DIR

SHOOTS_FILE = CONFIG_DIR / "shoots.json"

# Built-in curated shoot types
BUILTIN_SHOOTS = [
    {
        "id": "bath_georgian",
        "name": "Bath Georgian Editorial",
        "category": "Editorial Photography",
        "description": "Architectural editorial portraiture in dark oak Georgian study with 35mm lens and honey lighting",
        "model": "z_image_turbo_1.0_q8p.ckpt",
        "lora": "mystic_z_lora_f16.ckpt",
        "lora_weight": 1.0,
        "steps": 8,
        "width": 1024,
        "height": 1024,
        "cfg": 1.0,
        "refine_mode": "unified",
        "auto_refine": "true",
        "prompt_anchor": "Bath Georgian study, dark oak paneling, tall sash windows, 35mm lens, Three-Quarter 45 camera position, warm honey 3000K lighting",
        "is_builtin": True
    },
    {
        "id": "krea_mystic",
        "name": "Krea 2 Mystic Fashion",
        "category": "High Fashion",
        "description": "High fashion styling utilizing Krea 2 Turbo and Mystic Krea2 LoRA for editorial runway aesthetic",
        "model": "krea_2_turbo_q8p.ckpt",
        "lora": "mystic_krea2_v2_lora_f16.ckpt",
        "lora_weight": 1.0,
        "steps": 8,
        "width": 1024,
        "height": 1024,
        "cfg": 1.0,
        "refine_mode": "unified",
        "auto_refine": "true",
        "prompt_anchor": "high fashion editorial, tailored luxury fabrics, structured silhouette, studio rim lighting",
        "is_builtin": True
    },
    {
        "id": "vogue_portrait",
        "name": "Vogue Italia Studio (3:4)",
        "category": "Studio Portrait",
        "description": "Vertical 3:4 editorial portrait with Roversi shoulder-forward pose and pure ENI Shoot Bible lighting",
        "model": "z_image_turbo_1.0_q8p.ckpt",
        "lora": "mystic_z_lora_f16.ckpt",
        "lora_weight": 0.8,
        "steps": 8,
        "width": 896,
        "height": 1152,
        "cfg": 1.0,
        "refine_mode": "eni_bible",
        "auto_refine": "true",
        "prompt_anchor": "Vogue Italia editorial plate, Paolo Roversi style, 3-layer wardrobe, soft north-facing side daylight, 50mm lens",
        "is_builtin": True
    },
    {
        "id": "analog_35mm",
        "name": "35mm Analog Film Realism",
        "category": "Analog Film",
        "description": "Textured analog film look on 35mm with natural grain, skin pores, and soft daylight contrast",
        "model": "z_image_turbo_1.0_q8p.ckpt",
        "lora": "mystic_z_lora_f16.ckpt",
        "lora_weight": 0.6,
        "steps": 12,
        "width": 1152,
        "height": 896,
        "cfg": 1.5,
        "refine_mode": "visionary",
        "auto_refine": "true",
        "prompt_anchor": "35mm film photograph, Kodak Portra 400 texture, natural skin pores, realistic depth of field, subtle film grain",
        "is_builtin": True
    },
    {
        "id": "dark_fantasy",
        "name": "Dark Fantasy & Atmospheric Noir",
        "category": "Atmospheric Noir",
        "description": "Moody, high-contrast dark fantasy aesthetics with deep shadows, rim backlight, and rich textures",
        "model": "z_image_turbo_1.0_q8p.ckpt",
        "lora": "mystic_z_lora_f16.ckpt",
        "lora_weight": 1.0,
        "steps": 8,
        "width": 1024,
        "height": 1024,
        "cfg": 1.0,
        "refine_mode": "visionary",
        "auto_refine": "true",
        "prompt_anchor": "dark fantasy noir, volumetric rim lighting, dramatic chiaroscuro shadows, opulent velvet textures, atmospheric haze",
        "is_builtin": True
    },
    {
        "id": "raw_speed",
        "name": "Raw Direct Speed (No Refine)",
        "category": "Minimalist / Speed",
        "description": "Fast generation directly executing the exact raw prompt without LLM prompt refinement",
        "model": "z_image_turbo_1.0_q8p.ckpt",
        "lora": "none",
        "lora_weight": 0.0,
        "steps": 8,
        "width": 1024,
        "height": 1024,
        "cfg": 1.0,
        "refine_mode": "unified",
        "auto_refine": "false",
        "prompt_anchor": "",
        "is_builtin": True
    }
]


def _normalize_loras(data: dict) -> tuple:
    """Extract normalized LoRA list plus primary (lora, lora_weight) from a Draw Things config dict."""
    loras = []
    raw_loras = data.get("loras")
    if isinstance(raw_loras, list):
        for item in raw_loras:
            if isinstance(item, dict):
                l_file = str(item.get("file") or "").strip()
                if not l_file or l_file.lower() == "none":
                    continue
                try:
                    l_weight = float(item.get("weight", 1.0))
                except (TypeError, ValueError):
                    l_weight = 1.0
                entry = {
                    "file": l_file,
                    "weight": l_weight,
                    "mode": str(item.get("mode") or "all"),
                }
                if item.get("version"):
                    entry["version"] = item["version"]
                loras.append(entry)
            elif isinstance(item, str) and item.strip() and item.strip().lower() != "none":
                loras.append({"file": item.strip(), "weight": 1.0, "mode": "all"})

    if not loras and data.get("lora") and str(data["lora"]).strip().lower() != "none":
        try:
            w = float(data.get("lora_weight", 1.0))
        except (TypeError, ValueError):
            w = 1.0
        loras.append({"file": str(data["lora"]).strip(), "weight": w, "mode": "all"})

    primary_lora = loras[0]["file"] if loras else "none"
    primary_weight = loras[0]["weight"] if loras else 1.0
    return loras, primary_lora, primary_weight


def _extract_cfg_value(data: dict, default: float = 1.0) -> float:
    """Read guidance scale across Draw Things / Alfred naming variants."""
    for key in ("guidanceScale", "guidance_scale", "cfg"):
        if key in data and data[key] is not None:
            try:
                return float(data[key])
            except (TypeError, ValueError):
                pass
    return default


def load_custom_shoots(shoots_file: Optional[Path] = None) -> list:
    """Load user-defined custom shoot types from shoots.json."""
    target = Path(shoots_file).expanduser() if shoots_file else SHOOTS_FILE
    if not target.exists():
        return []
    try:
        with open(target, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
    except Exception as e:
        sys.stderr.write(f"Warning: Failed to load custom shoots: {e}\n")
    return []


def save_custom_shoots(shoots: list, shoots_file: Optional[Path] = None):
    """Save user-defined custom shoot types to shoots.json atomically."""
    target = Path(shoots_file).expanduser() if shoots_file else SHOOTS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(shoots, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(str(tmp_path), str(target))
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def sync_shoots_from_presets(presets_map: dict, shoots_file: Optional[Path] = None) -> dict:
    """
    Sync Draw Things custom_configs.json presets into shoots.json.
    Preserves all manual custom shoots (source != 'drawthings_preset').
    """
    target_file = Path(shoots_file).expanduser() if shoots_file else SHOOTS_FILE
    existing_all = load_custom_shoots(target_file)
    manual_shoots = [s for s in existing_all if isinstance(s, dict) and s.get("source") != "drawthings_preset"]
    existing_synced = {
        s.get("id"): s
        for s in existing_all
        if isinstance(s, dict) and s.get("source") == "drawthings_preset" and s.get("id")
    }

    used_ids = {s.get("id") for s in manual_shoots if s.get("id")}
    synced_entries = []
    added = []
    updated = []
    unchanged = []

    for raw_name, raw_cfg in (presets_map or {}).items():
        if not isinstance(raw_name, str) or not raw_name.strip() or not isinstance(raw_cfg, dict):
            continue
        clean_name = raw_name.strip()
        cfg = raw_cfg.get("configuration") if isinstance(raw_cfg.get("configuration"), dict) else raw_cfg

        base_slug = re.sub(r"[^\w]+", "_", clean_name.lower()).strip("_") or "preset"
        base_id = f"dt_{base_slug}"
        shoot_id = base_id
        suffix = 2
        while shoot_id in used_ids:
            shoot_id = f"{base_id}_{suffix}"
            suffix += 1
        used_ids.add(shoot_id)

        loras, primary_lora, primary_weight = _normalize_loras(cfg)
        model = str(cfg.get("model") or "z_image_turbo_1.0_q8p.ckpt")
        try:
            steps = int(cfg.get("steps", 8))
        except (TypeError, ValueError):
            steps = 8
        try:
            width = int(cfg.get("width", 1024))
        except (TypeError, ValueError):
            width = 1024
        try:
            height = int(cfg.get("height", 1024))
        except (TypeError, ValueError):
            height = 1024
        cfg_val = _extract_cfg_value(cfg, 1.0)
        try:
            strength = float(cfg.get("strength", 1.0))
        except (TypeError, ValueError):
            strength = 1.0

        prev = existing_synced.get(shoot_id, {})
        summary_parts = [model, f"{width}x{height}", f"{steps} steps"]
        if loras:
            summary_parts.append(f"{len(loras)} LoRA(s)")

        entry = {
            "id": shoot_id,
            "name": clean_name,
            "category": "Draw Things Preset",
            "source": "drawthings_preset",
            "description": " | ".join(summary_parts),
            "model": model,
            "loras": loras,
            "lora": primary_lora,
            "lora_weight": primary_weight,
            "steps": steps,
            "width": width,
            "height": height,
            "cfg": cfg_val,
            "strength": strength,
            "upscaler": str(cfg.get("upscaler") or ""),
            "raw_config": cfg,
            "refine_mode": prev.get("refine_mode", "unified"),
            "auto_refine": str(prev.get("auto_refine", "false")).lower(),
            "prompt_anchor": prev.get("prompt_anchor", ""),
            "is_builtin": False,
        }
        if cfg.get("sampler") is not None:
            entry["sampler"] = cfg["sampler"]
        if cfg.get("shift") is not None:
            entry["shift"] = cfg["shift"]

        if shoot_id not in existing_synced:
            added.append(clean_name)
        elif existing_synced[shoot_id] != entry:
            updated.append(clean_name)
        else:
            unchanged.append(clean_name)

        synced_entries.append(entry)

    new_ids = {e["id"] for e in synced_entries}
    removed = [s.get("name", sid) for sid, s in existing_synced.items() if sid not in new_ids]

    if added or updated or removed:
        save_custom_shoots(manual_shoots + synced_entries, shoots_file=target_file)

    return {
        "added": added,
        "updated": updated,
        "removed": removed,
        "unchanged": unchanged,
        "total": len(synced_entries),
    }


def get_all_shoots() -> list:
    """Get complete list of all shoot types (built-in + custom user shoots)."""
    custom = load_custom_shoots()
    # Merge custom shoots, avoiding duplicate IDs
    all_shoots = list(BUILTIN_SHOOTS)
    builtin_ids = {s["id"] for s in BUILTIN_SHOOTS}

    for c in custom:
        if c.get("id") not in builtin_ids:
            c["is_builtin"] = False
            all_shoots.append(c)

    return all_shoots


def get_shoot_by_id(shoot_id: str) -> dict:
    """Look up a shoot type by ID or sanitized name."""
    if not shoot_id:
        return BUILTIN_SHOOTS[0]

    s_clean = shoot_id.strip().lower()
    for s in get_all_shoots():
        if s["id"].lower() == s_clean or s["name"].lower() == s_clean:
            return s

    # Partial match fallback
    for s in get_all_shoots():
        if s_clean in s["id"].lower() or s_clean in s["name"].lower():
            return s

    return BUILTIN_SHOOTS[0]


def get_active_shoot() -> dict:
    """Get the currently active Shoot Type from workflow config."""
    config = load_config()
    active_id = config.get("active_shoot", "bath_georgian")
    return get_shoot_by_id(active_id)


def activate_shoot(shoot_id: str) -> dict:
    """
    Activate a shoot type by applying all its bundled settings to config.json.
    Returns the updated configuration.
    """
    shoot = get_shoot_by_id(shoot_id)
    loras, primary_lora, primary_weight = _normalize_loras(shoot)
    updates = {
        "active_shoot": shoot["id"],
        "default_model": shoot.get("model", "z_image_turbo_1.0_q8p.ckpt"),
        "default_lora": primary_lora,
        "default_lora_weight": float(primary_weight),
        "default_loras": loras,
        "default_steps": int(shoot.get("steps", 8)),
        "default_width": int(shoot.get("width", 1024)),
        "default_height": int(shoot.get("height", 1024)),
        "default_cfg": float(shoot.get("cfg", 1.0)),
        "default_shift": shoot.get("shift", ""),
        "default_sampler": shoot.get("sampler", ""),
        "refine_mode": shoot.get("refine_mode", "unified"),
        "auto_refine": str(shoot.get("auto_refine", "true")).lower()
    }

    updated_config = save_config(updates)
    return updated_config


def save_current_as_shoot(name: str, category: str = "Custom Shoot", description: str = "") -> dict:
    """Save the current active workflow settings as a new custom Shoot Type."""
    config = load_config()

    clean_name = name.strip()
    if not clean_name:
        clean_name = f"Custom Shoot {len(load_custom_shoots()) + 1}"

    shoot_id = re.sub(r"[^\w]+", "_", clean_name.lower()).strip("_")

    new_shoot = {
        "id": shoot_id,
        "name": clean_name,
        "category": category or "Custom Shoot",
        "description": description or f"Custom configuration set with {config.get('default_model', 'model')}",
        "model": config.get("default_model", "z_image_turbo_1.0_q8p.ckpt"),
        "lora": config.get("default_lora", "none"),
        "lora_weight": float(config.get("default_lora_weight", 1.0)),
        "steps": int(config.get("default_steps", 8)),
        "width": int(config.get("default_width", 1024)),
        "height": int(config.get("default_height", 1024)),
        "cfg": float(config.get("default_cfg", 1.0)),
        "refine_mode": config.get("refine_mode", "unified"),
        "auto_refine": str(config.get("auto_refine", "true")).lower(),
        "prompt_anchor": config.get("prompt_anchor", ""),
        "is_builtin": False
    }

    custom = load_custom_shoots()
    # Replace if ID exists, otherwise append
    custom = [s for s in custom if s.get("id") != shoot_id]
    custom.append(new_shoot)
    save_custom_shoots(custom)

    # Set as active shoot
    save_config({"active_shoot": shoot_id})
    return new_shoot


def import_shoot_from_json(json_input: str, custom_name: str = "") -> dict:
    """
    Import a Draw Things configuration set from JSON string or dict.
    Accepts standard Draw Things export dictionaries or raw CLI configurations.
    """
    if isinstance(json_input, str):
        data = json.loads(json_input)
    else:
        data = json_input

    name = custom_name or data.get("name") or data.get("title") or "Imported Shoot Set"
    shoot_id = re.sub(r"[^\w]+", "_", name.lower()).strip("_")

    # Extract model
    model = data.get("model") or data.get("base_model") or data.get("default_model", "z_image_turbo_1.0_q8p.ckpt")

    # Extract LoRAs (single + multi-LoRA)
    loras, lora, lora_weight = _normalize_loras(data)

    steps = int(data.get("steps", data.get("num_inference_steps", 8)))
    width = int(data.get("width", data.get("image_width", 1024)))
    height = int(data.get("height", data.get("image_height", 1024)))
    cfg = _extract_cfg_value(data, 1.0)
    refine_mode = data.get("refine_mode", "unified")
    auto_refine = str(data.get("auto_refine", "true")).lower()

    imported_shoot = {
        "id": shoot_id,
        "name": name,
        "category": data.get("category", "Imported Configuration"),
        "description": data.get("description", f"Imported Draw Things configuration for {model}"),
        "model": model,
        "loras": loras,
        "lora": lora,
        "lora_weight": lora_weight,
        "steps": steps,
        "width": width,
        "height": height,
        "cfg": cfg,
        "refine_mode": refine_mode,
        "auto_refine": auto_refine,
        "prompt_anchor": data.get("prompt_anchor", ""),
        "raw_config": data,
        "is_builtin": False
    }
    if data.get("shift") is not None:
        imported_shoot["shift"] = data["shift"]
    if data.get("sampler") is not None:
        imported_shoot["sampler"] = data["sampler"]

    custom = load_custom_shoots()
    custom = [s for s in custom if s.get("id") != shoot_id]
    custom.append(imported_shoot)
    save_custom_shoots(custom)

    activate_shoot(shoot_id)
    return imported_shoot


def delete_custom_shoot(shoot_id: str) -> bool:
    """Delete a custom shoot type by ID (built-ins are protected)."""
    custom = load_custom_shoots()
    initial_len = len(custom)
    custom = [s for s in custom if s.get("id") != shoot_id]

    if len(custom) < initial_len:
        save_custom_shoots(custom)
        config = load_config()
        if config.get("active_shoot") == shoot_id:
            activate_shoot("bath_georgian")
        return True
    return False


def export_shoot_to_json(shoot_id: str = None) -> str:
    """Export a shoot type as standard Draw Things JSON configuration."""
    shoot = get_shoot_by_id(shoot_id) if shoot_id else get_active_shoot()
    default_ver = "z_image" if "z_image" in shoot["model"] else "krea_2"
    loras, _, _ = _normalize_loras(shoot)
    exported_loras = [
        {
            "file": item["file"],
            "weight": item["weight"],
            "version": item.get("version", default_ver),
        }
        for item in loras
    ]
    export_data = {
        "name": shoot["name"],
        "category": shoot.get("category", "Shoot Type"),
        "description": shoot.get("description", ""),
        "model": shoot["model"],
        "loras": exported_loras,
        "steps": shoot["steps"],
        "width": shoot["width"],
        "height": shoot["height"],
        "guidance_scale": shoot["cfg"],
        "refine_mode": shoot.get("refine_mode", "unified"),
        "auto_refine": shoot.get("auto_refine", "true"),
        "prompt_anchor": shoot.get("prompt_anchor", "")
    }
    if shoot.get("shift") is not None:
        export_data["shift"] = shoot["shift"]
    if shoot.get("sampler") is not None:
        export_data["sampler"] = shoot["sampler"]
    return json.dumps(export_data, indent=2)


if __name__ == "__main__":
    shoots = get_all_shoots()
    active = get_active_shoot()
    print(f"Total Shoot Types: {len(shoots)}")
    print(f"Active Shoot: {active['name']} ({active['id']})")
    for s in shoots:
        print(f" - [{s['id']}] {s['name']}: {s['model']} | {s['lora']} ({s['lora_weight']}) | {s['width']}x{s['height']}")
