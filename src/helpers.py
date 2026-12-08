#!/usr/bin/env python3
"""
Helper utilities for Draw Things Alfred Workflow.
Handles CLI detection, configuration management, and Alfred JSON responses.
"""

import os
import sys
import json
import subprocess
import shutil
from pathlib import Path

# Paths
CONFIG_DIR = Path.home() / ".config" / "drawthings-alfred"
CONFIG_FILE = CONFIG_DIR / "config.json"

# Default configuration values
DEFAULT_CONFIG = {
    "cli_path": "",
    "default_model": "z_image_turbo_1.0_q8p.ckpt",
    "default_lora": "mystic_z_lora_f16.ckpt",
    "default_lora_weight": 1.0,
    "default_steps": 8,
    "default_width": 1024,
    "default_height": 1024,
    "default_cfg": 1.0,
    "default_seed": -1,
    "default_strength": 1.0,
    "negative_prompt": "",
    "output_dir": str(Path.home() / "Pictures" / "DrawThings"),
    "open_after": "true",
    "copy_to_clipboard": "false",
    "cloud_compute": "false",
    "auto_refine": "false",
    "refine_mode": "unified",
    "active_shoot": "bath_georgian",
    "llm_model": "llama3:latest",
    "download_missing": "true",
    "custom_configs_path": "",
    "drawthings_scripts_dir": ""
}


def find_cli_path() -> str:
    """Find the draw-things-cli binary path."""
    env_cli = os.environ.get("CLI_PATH", "").strip()
    if env_cli and os.path.isfile(env_cli) and os.access(env_cli, os.X_OK):
        return env_cli

    candidate_paths = [
        Path.home() / ".local" / "bin" / "draw-things-cli",
        Path("/opt/homebrew/bin/draw-things-cli"),
        Path("/usr/local/bin/draw-things-cli"),
    ]

    for path in candidate_paths:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)

    which_path = shutil.which("draw-things-cli")
    if which_path:
        return which_path

    return str(Path.home() / ".local" / "bin" / "draw-things-cli")


def get_drawthings_models_dir() -> Path:
    """Get standard Draw Things app Models directory on macOS."""
    env_dir = os.environ.get("DRAWTHINGS_MODELS_DIR", "").strip()
    if env_dir:
        p = Path(env_dir)
        if p.exists():
            return p

    app_models_dir = Path.home() / "Library" / "Containers" / "com.liuliu.draw-things" / "Data" / "Documents" / "Models"
    if app_models_dir.exists():
        return app_models_dir

    return app_models_dir


def load_config() -> dict:
    """Load configuration from ~/.config/drawthings-alfred/config.json with default fallbacks."""
    config = DEFAULT_CONFIG.copy()

    for key in list(config.keys()):
        env_val = os.environ.get(key.upper())
        if env_val is not None and env_val.strip() != "":
            config[key] = env_val.strip()

    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                user_cfg = json.load(f)
                if isinstance(user_cfg, dict):
                    config.update(user_cfg)
        except Exception as e:
            sys.stderr.write(f"Warning: Failed to read config.json: {e}\n")

    return config


def save_config(updates: dict) -> dict:
    """Update and persist settings to ~/.config/drawthings-alfred/config.json."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    current = {}
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                current = json.load(f)
        except Exception:
            current = {}

    current.update(updates)

    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(current, f, indent=2)

    sys.stderr.write(f"Persisted configuration updates: {updates}\n")
    return load_config()


def alfred_output(items: list):
    """Output JSON for Alfred Script Filter."""
    payload = {"items": items}
    print(json.dumps(payload))


def alfred_error_item(title: str, subtitle: str) -> dict:
    """Format single error item dictionary for Alfred JSON."""
    return {
        "title": title,
        "subtitle": subtitle,
        "valid": False,
        "icon": {"path": "icon.png"}
    }


if __name__ == "__main__":
    cfg = load_config()
    print(json.dumps(cfg, indent=2))
