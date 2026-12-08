#!/usr/bin/env python3
"""
Action dispatcher for Draw Things Saved Presets Sync (dt:sync).
Executes sync, header injection, clipboard copy, Shoot Type import,
LaunchAgent watcher toggling, Finder reveal, and sync path overrides.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Tuple

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import load_config, save_config
from preset_sync import (
    build_header_snippet,
    get_custom_configs_path,
    get_drawthings_scripts_dir,
    get_launchagent_status,
    inspect_presets_source,
    install_launchagent,
    sync_all_scripts,
    sync_single_script,
    uninstall_launchagent,
)
from shoots import import_shoot_from_json


def copy_text_to_clipboard(text: str) -> Tuple[bool, str]:
    """Copy UTF-8 text to the macOS clipboard via pbcopy."""
    try:
        proc = subprocess.Popen(
            ["pbcopy"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        _, err = proc.communicate(input=text.encode("utf-8"), timeout=5)
        if proc.returncode != 0:
            err_msg = err.decode("utf-8", errors="replace").strip() or f"exit {proc.returncode}"
            return False, err_msg
        return True, ""
    except Exception as exc:
        return False, str(exc)


def handle_action(payload: dict) -> str:
    """Execute a dt:sync action payload and return a concise status message."""
    action = payload.get("action", "")
    config = load_config()
    configs_path = get_custom_configs_path(config)
    scripts_dir = get_drawthings_scripts_dir(config)

    if action == "sync_all":
        res = sync_all_scripts(scripts_dir=scripts_dir, configs_path=configs_path)
        if not res["ok"]:
            return f"⚠️ {res['error']}"
        updated_cnt = len(res["updated"])
        unchanged_cnt = len(res["unchanged"])
        unmarked_cnt = len(res["unmarked"])
        shoots_info = res.get("shoots_sync") or {}
        shoots_total = shoots_info.get("total", 0)
        shoots_note = f", {shoots_total} CLI shoots synced" if shoots_info and "error" not in shoots_info else ""
        return (
            f"🔄 Synced {res['preset_count']} presets: "
            f"{updated_cnt} updated, {unchanged_cnt} unchanged, {unmarked_cnt} unmarked"
            f"{shoots_note}"
        )

    if action == "sync_script":
        raw_path = str(payload.get("script_path", "")).strip()
        if not raw_path:
            return "⚠️ Missing script_path parameter"
        inject = bool(payload.get("inject_if_missing", True))
        copy_clip = bool(payload.get("copy_to_clipboard", False))

        res = sync_single_script(
            Path(raw_path),
            configs_path=configs_path,
            inject_if_missing=inject,
        )
        if not res["ok"]:
            return f"⚠️ {res['error']}"

        verb = "Injected header & synced" if res.get("injected") else (
            "Synced" if res.get("changed") else "Already up to date"
        )
        msg = f"✅ {verb}: {res['name']} ({res['preset_count']} presets)"

        if copy_clip and "content" in res:
            ok, err = copy_text_to_clipboard(res["content"])
            if ok:
                msg += " & copied script to clipboard"
            else:
                msg += f" (clipboard copy failed: {err})"
        return msg

    if action == "copy_header":
        populated = bool(payload.get("populated", True))
        if populated:
            source = inspect_presets_source(configs_path)
            if not source["exists"] or not source["valid"]:
                return f"⚠️ {source['error']}"
            snippet = build_header_snippet(source["presets_map"])
            ok, err = copy_text_to_clipboard(snippet)
            if not ok:
                return f"⚠️ Failed to copy header to clipboard: {err}"
            return f"📋 Copied synced-presets header ({len(source['presets_map'])} presets) to clipboard"

        snippet = build_header_snippet({})
        ok, err = copy_text_to_clipboard(snippet)
        if not ok:
            return f"⚠️ Failed to copy template header: {err}"
        return "📋 Copied empty synced-presets template header to clipboard"

    if action == "copy_preset_snippet":
        name = str(payload.get("name", "")).strip()
        source = inspect_presets_source(configs_path)
        if not source["exists"] or not source["valid"]:
            return f"⚠️ {source['error']}"
        if name not in source["presets_map"]:
            return f"⚠️ Preset '{name}' not found in custom_configs.json"
        snippet = f"const config = loadPreset({json.dumps(name)});"
        ok, err = copy_text_to_clipboard(snippet)
        if not ok:
            return f"⚠️ Failed to copy snippet: {err}"
        return f"📋 Copied loadPreset(\"{name}\") snippet to clipboard"

    if action == "copy_preset_json":
        name = str(payload.get("name", "")).strip()
        source = inspect_presets_source(configs_path)
        if not source["exists"] or not source["valid"]:
            return f"⚠️ {source['error']}"
        if name not in source["presets_map"]:
            return f"⚠️ Preset '{name}' not found in custom_configs.json"
        pretty_json = json.dumps(source["presets_map"][name], indent=2, sort_keys=True)
        ok, err = copy_text_to_clipboard(pretty_json)
        if not ok:
            return f"⚠️ Failed to copy JSON: {err}"
        return f"📋 Copied JSON config for '{name}' to clipboard"

    if action == "import_preset_to_shoot":
        name = str(payload.get("name", "")).strip()
        source = inspect_presets_source(configs_path)
        if not source["exists"] or not source["valid"]:
            return f"⚠️ {source['error']}"
        if name not in source["presets_map"]:
            return f"⚠️ Preset '{name}' not found in custom_configs.json"
        preset_payload = {"name": name, **source["presets_map"][name]}
        imported = import_shoot_from_json(preset_payload, custom_name=name)
        return f"🎬 Imported preset '{imported['name']}' into Shoot Types ({imported['model']})"

    if action == "toggle_watcher":
        status = get_launchagent_status()
        if status["installed"]:
            uninstall_launchagent()
            return "⏸️ Disabled background Draw Things preset watcher"

        install_res = install_launchagent(configs_path=configs_path, scripts_dir=scripts_dir)
        sync_note = ""
        if configs_path.exists() and scripts_dir.exists():
            sync_res = sync_all_scripts(scripts_dir=scripts_dir, configs_path=configs_path)
            if sync_res["ok"]:
                shoots_total = (sync_res.get("shoots_sync") or {}).get("total", 0)
                sync_note = f" | Synced {len(sync_res['updated'])} script(s), {shoots_total} CLI shoot(s)"
        return f"⚡ Enabled background preset watcher on {configs_path.parent}{sync_note} ({install_res['label']})"

    if action in ("open_path", "reveal_path"):
        raw_target = str(payload.get("path", "")).strip()
        if not raw_target:
            return "⚠️ Missing path parameter"
        target = Path(raw_target).expanduser()
        if not target.exists():
            return f"⚠️ Path does not exist: {target}"
        cmd = ["open", "-R", str(target)] if action == "reveal_path" else ["open", str(target)]
        subprocess.run(cmd, check=False)
        verb = "Revealed in Finder" if action == "reveal_path" else "Opened"
        return f"📂 {verb}: {target.name}"

    if action == "set_sync_path":
        key = str(payload.get("key", "")).strip()
        value = str(payload.get("value", "")).strip()
        if key not in ("custom_configs_path", "drawthings_scripts_dir"):
            return f"⚠️ Unsupported sync path key: {key}"

        stored_val = "" if value.lower() in ("reset", "default", "clear") else value
        updated_cfg = save_config({key: stored_val})

        if get_launchagent_status()["installed"]:
            new_configs = get_custom_configs_path(updated_cfg)
            new_scripts = get_drawthings_scripts_dir(updated_cfg)
            install_launchagent(
                configs_path=new_configs,
                scripts_dir=new_scripts,
                run_launchctl=(sys.platform == "darwin"),
            )

        label = "Presets path" if key == "custom_configs_path" else "Scripts folder"
        disp = stored_val if stored_val else "Draw Things default"
        return f"⚙️ Updated {label} to: {disp}"

    return f"⚠️ Unknown dt:sync action: {action}"


def main() -> int:
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print("⚠️ Error: No dt:sync action specified.")
        return 1

    raw_arg = sys.argv[1].strip()
    try:
        payload = json.loads(raw_arg)
    except json.JSONDecodeError as exc:
        print(f"⚠️ Invalid dt:sync payload: {exc}")
        return 1

    if not isinstance(payload, dict):
        print("⚠️ Invalid dt:sync payload: expected JSON object.")
        return 1

    message = handle_action(payload)
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
