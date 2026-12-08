#!/usr/bin/env python3
"""
Draw Things Saved Presets Sync Engine.

Reads Draw Things' saved Configuration presets (custom_configs.json) and syncs
them into Draw Things JavaScript files between marker comments, injects the
synced-presets header block + loadPreset() helper, and manages an optional
macOS launchd WatchPaths background watcher.

Python 3.9+ standard library only.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
import time
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import CONFIG_DIR, load_config
from shoots import sync_shoots_from_presets

MARKER_START = "// === BEGIN_SYNCED_PRESETS ==="
MARKER_END = "// === END_SYNCED_PRESETS ==="
MARKER_PATTERN = re.compile(
    rf"{re.escape(MARKER_START)}.*?{re.escape(MARKER_END)}",
    re.DOTALL,
)
API_HEADER_PATTERN = re.compile(r"^\s*//@api-")

LAUNCHAGENT_LABEL = "com.antigravity.drawthings.preset-sync"
STATE_FILE = CONFIG_DIR / "preset_sync_state.json"


def get_drawthings_docs_dir() -> Path:
    """Return the default macOS Draw Things sandboxed Documents directory."""
    return (
        Path.home()
        / "Library"
        / "Containers"
        / "com.liuliu.draw-things"
        / "Data"
        / "Documents"
    )


def get_custom_configs_path(config: Optional[dict] = None) -> Path:
    """Resolve the path to Draw Things' custom_configs.json."""
    cfg = load_config() if config is None else config
    raw = str(cfg.get("custom_configs_path") or "").strip()
    if not raw and config is None:
        raw = os.environ.get("CUSTOM_CONFIGS_PATH", "").strip()

    if raw:
        expanded = Path(raw).expanduser()
        if raw.endswith(("/", os.sep)) or expanded.is_dir():
            return expanded / "custom_configs.json"
        return expanded

    env_models_dir = os.environ.get("DRAWTHINGS_MODELS_DIR", "").strip()
    if env_models_dir:
        return Path(env_models_dir).expanduser() / "custom_configs.json"

    return get_drawthings_docs_dir() / "Models" / "custom_configs.json"


def get_drawthings_scripts_dir(config: Optional[dict] = None) -> Path:
    """Resolve the path to Draw Things' Scripts directory."""
    cfg = load_config() if config is None else config
    raw = str(cfg.get("drawthings_scripts_dir") or "").strip()
    if not raw and config is None:
        raw = os.environ.get("DRAWTHINGS_SCRIPTS_DIR", "").strip()

    if raw:
        return Path(raw).expanduser()

    return get_drawthings_docs_dir() / "Scripts"


def inspect_presets_source(configs_path: Optional[Path] = None) -> dict:
    """Inspect custom_configs.json and return status plus parsed presets."""
    target = Path(configs_path).expanduser() if configs_path else get_custom_configs_path()
    result = {
        "path": target,
        "exists": target.exists(),
        "valid": False,
        "error": None,
        "entries": [],
        "presets_map": {},
    }

    if not target.exists():
        result["error"] = f"custom_configs.json not found at {target}"
        return result

    if target.is_dir():
        result["error"] = f"Expected file but found directory at {target}"
        return result

    try:
        raw_text = target.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except Exception as exc:
        result["error"] = f"Failed to parse {target.name}: {exc}"
        return result

    if not isinstance(data, list):
        result["error"] = f"Expected JSON array in {target.name}, got {type(data).__name__}"
        return result

    entries: List[dict] = []
    presets_map: Dict[str, dict] = {}
    for item in data:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        configuration = item.get("configuration")
        if isinstance(name, str) and name.strip() and isinstance(configuration, dict):
            entries.append(item)
            presets_map[name] = configuration

    result["valid"] = True
    result["entries"] = entries
    result["presets_map"] = presets_map
    return result


def load_saved_presets(configs_path: Optional[Path] = None) -> Tuple[List[dict], Dict[str, dict]]:
    """Load saved Configuration presets from custom_configs.json."""
    info = inspect_presets_source(configs_path)
    if not info["valid"] and info["exists"] and info["error"]:
        sys.stderr.write(f"Warning: {info['error']}\n")
    return info["entries"], info["presets_map"]


def format_preset_summary(entry: dict) -> str:
    """Format a compact one-line summary for an Alfred subtitle."""
    cfg = entry.get("configuration") if isinstance(entry.get("configuration"), dict) else entry
    if not isinstance(cfg, dict):
        return "Invalid preset configuration"

    parts: List[str] = []
    model = cfg.get("model")
    if model:
        parts.append(str(model))

    width = cfg.get("width")
    height = cfg.get("height")
    if width and height:
        parts.append(f"{width}x{height}")

    steps = cfg.get("steps")
    if steps is not None:
        parts.append(f"{steps} steps")

    guidance = cfg.get("guidanceScale")
    if guidance is not None:
        parts.append(f"CFG {guidance}")

    loras = cfg.get("loras")
    if isinstance(loras, list) and loras:
        lora_names = [
            str(l.get("file"))
            for l in loras
            if isinstance(l, dict) and l.get("file")
        ]
        if len(lora_names) == 1:
            parts.append(f"LoRA: {lora_names[0]}")
        elif len(lora_names) > 1:
            parts.append(f"{len(lora_names)} LoRAs ({lora_names[0]}, ...)")
        else:
            parts.append(f"{len(loras)} LoRA(s)")

    return " | ".join(parts) if parts else "Custom Draw Things configuration"


def build_presets_block(presets_map: Dict[str, dict]) -> str:
    """Build the marker-delimited SAVED_PRESETS JavaScript block."""
    serialized = json.dumps(presets_map, indent=2, sort_keys=True, ensure_ascii=True)
    return (
        f"{MARKER_START}\n"
        f"// Auto-synced from Draw Things custom_configs.json — do not edit between markers\n"
        f"const SAVED_PRESETS = {serialized};\n"
        f"{MARKER_END}"
    )


def build_header_snippet(presets_map: Optional[Dict[str, dict]] = None) -> str:
    """Build the full synced-presets header block including loadPreset()."""
    block = build_presets_block(presets_map or {})
    helper = (
        "function loadPreset(name, overrides = {}) {\n"
        "  const preset = SAVED_PRESETS[name];\n"
        "  if (!preset) {\n"
        "    throw new Error(\n"
        '      `Saved preset "${name}" not found in SAVED_PRESETS. Run Alfred dt:sync to update.`\n'
        "    );\n"
        "  }\n"
        "  // Merge onto pipeline.configuration because custom_configs.json omits `id`\n"
        "  // and older presets may omit newly added Draw Things fields required by pipeline.run().\n"
        "  return Object.assign({}, pipeline.configuration, preset, overrides);\n"
        "}"
    )
    return f"{block}\n\n{helper}"


def script_has_sync_markers(text: str) -> bool:
    """Return True when text contains a valid BEGIN/END synced-presets marker pair."""
    return MARKER_PATTERN.search(text) is not None


def sync_script_text(text: str, presets_map: Dict[str, dict]) -> Tuple[str, bool]:
    """Replace the synced-presets marker block in a script string."""
    if not script_has_sync_markers(text):
        return text, False
    block = build_presets_block(presets_map)
    updated = MARKER_PATTERN.sub(lambda _: block, text, count=1)
    return updated, updated != text


def inject_header_into_script_text(
    text: str,
    presets_map: Optional[Dict[str, dict]] = None,
) -> Tuple[str, bool]:
    """Insert synced-presets header into a script, or update markers if already present."""
    resolved_map = presets_map or {}
    if script_has_sync_markers(text):
        return sync_script_text(text, resolved_map)

    snippet = build_header_snippet(resolved_map)
    if not text.strip():
        return f"//@api-1.0\n\n{snippet}\n", True

    lines = text.splitlines(keepends=True)
    first_non_empty_idx: Optional[int] = None
    for idx, line in enumerate(lines):
        if line.strip():
            first_non_empty_idx = idx
            break

    if first_non_empty_idx is not None and API_HEADER_PATTERN.match(lines[first_non_empty_idx]):
        api_line = lines[first_non_empty_idx]
        if not api_line.endswith("\n"):
            api_line += "\n"
        prefix = "".join(lines[:first_non_empty_idx]) + api_line
        rest = "".join(lines[first_non_empty_idx + 1 :]).lstrip("\r\n")
        if rest:
            updated = f"{prefix}\n{snippet}\n\n{rest}"
        else:
            updated = f"{prefix}\n{snippet}\n"
        return updated, updated != text

    body = text.lstrip("\r\n")
    updated = f"{snippet}\n\n{body}" if body else f"{snippet}\n"
    return updated, updated != text


def script_is_in_sync(text: str, presets_map: Dict[str, dict]) -> bool:
    """Return True if script has markers and matches presets_map identically."""
    if not script_has_sync_markers(text):
        return False
    _, changed = sync_script_text(text, presets_map)
    return not changed


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write bytes atomically using a temporary file in the target directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp_path), str(path))
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def atomic_write_text(path: Path, content: str) -> None:
    """Write UTF-8 text atomically."""
    atomic_write_bytes(path, content.encode("utf-8"))


def discover_scripts(
    scripts_dir: Optional[Path] = None,
    presets_map: Optional[Dict[str, dict]] = None,
) -> List[dict]:
    """List Draw Things .js scripts sorted by modification time descending."""
    target_dir = Path(scripts_dir).expanduser() if scripts_dir else get_drawthings_scripts_dir()
    if not target_dir.exists() or not target_dir.is_dir():
        return []

    if presets_map is None:
        _, presets_map = load_saved_presets()

    scripts: List[dict] = []
    for entry in target_dir.iterdir():
        if not entry.is_file() or entry.suffix.lower() != ".js":
            continue
        try:
            stat = entry.stat()
            text = entry.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        has_markers = script_has_sync_markers(text)
        in_sync = script_is_in_sync(text, presets_map) if has_markers else False
        scripts.append(
            {
                "name": entry.name,
                "path": str(entry),
                "mtime": stat.st_mtime,
                "size_bytes": stat.st_size,
                "has_markers": has_markers,
                "in_sync": in_sync,
            }
        )

    scripts.sort(key=lambda item: (-item["mtime"], item["name"].lower()))
    return scripts


def load_sync_state(state_file: Optional[Path] = None) -> dict:
    """Read last preset sync metadata from state JSON."""
    target = state_file or STATE_FILE
    if not target.exists():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_sync_state(state: dict, state_file: Optional[Path] = None) -> None:
    """Persist last preset sync metadata atomically."""
    target = state_file or STATE_FILE
    atomic_write_text(target, json.dumps(state, indent=2, sort_keys=True) + "\n")


def sync_single_script(
    script_path: Path,
    configs_path: Optional[Path] = None,
    inject_if_missing: bool = False,
) -> dict:
    """Sync presets into a single .js script file."""
    target_script = Path(script_path).expanduser()
    source = inspect_presets_source(configs_path)
    if not source["exists"] or not source["valid"]:
        return {
            "ok": False,
            "error": source["error"] or "Failed to load saved presets",
            "changed": False,
            "injected": False,
            "has_markers": False,
            "path": str(target_script),
            "name": target_script.name,
            "preset_count": 0,
        }

    if not target_script.exists() or not target_script.is_file():
        return {
            "ok": False,
            "error": f"Script file not found: {target_script}",
            "changed": False,
            "injected": False,
            "has_markers": False,
            "path": str(target_script),
            "name": target_script.name,
            "preset_count": len(source["presets_map"]),
        }

    text = target_script.read_text(encoding="utf-8")
    has_markers = script_has_sync_markers(text)
    if has_markers:
        updated, changed = sync_script_text(text, source["presets_map"])
        injected = False
    elif inject_if_missing:
        updated, changed = inject_header_into_script_text(text, source["presets_map"])
        injected = True
    else:
        return {
            "ok": False,
            "error": f"Script '{target_script.name}' does not have sync markers",
            "changed": False,
            "injected": False,
            "has_markers": False,
            "path": str(target_script),
            "name": target_script.name,
            "preset_count": len(source["presets_map"]),
        }

    if changed:
        atomic_write_text(target_script, updated)

    return {
        "ok": True,
        "changed": changed,
        "injected": injected,
        "has_markers": True,
        "path": str(target_script),
        "name": target_script.name,
        "preset_count": len(source["presets_map"]),
        "content": updated,
    }


def sync_all_scripts(
    scripts_dir: Optional[Path] = None,
    configs_path: Optional[Path] = None,
    state_file: Optional[Path] = None,
    sync_shoots: bool = True,
    shoots_file: Optional[Path] = None,
) -> dict:
    """Sync all marker-enabled .js scripts in Draw Things' Scripts directory and CLI Shoot Types."""
    target_scripts_dir = (
        Path(scripts_dir).expanduser() if scripts_dir else get_drawthings_scripts_dir()
    )
    target_configs_path = (
        Path(configs_path).expanduser() if configs_path else get_custom_configs_path()
    )

    source = inspect_presets_source(target_configs_path)
    if not source["exists"] or not source["valid"]:
        return {
            "ok": False,
            "error": source["error"] or "Failed to load saved presets",
            "updated": [],
            "unchanged": [],
            "unmarked": [],
            "preset_count": 0,
            "configs_path": str(target_configs_path),
            "scripts_dir": str(target_scripts_dir),
        }

    if not target_scripts_dir.exists() or not target_scripts_dir.is_dir():
        return {
            "ok": False,
            "error": f"Scripts directory not found at {target_scripts_dir}",
            "updated": [],
            "unchanged": [],
            "unmarked": [],
            "preset_count": len(source["presets_map"]),
            "configs_path": str(target_configs_path),
            "scripts_dir": str(target_scripts_dir),
        }

    updated: List[str] = []
    unchanged: List[str] = []
    unmarked: List[str] = []

    scripts = discover_scripts(target_scripts_dir, presets_map=source["presets_map"])
    for item in scripts:
        p = Path(item["path"])
        if not item["has_markers"]:
            unmarked.append(item["name"])
            continue
        text = p.read_text(encoding="utf-8")
        new_text, changed = sync_script_text(text, source["presets_map"])
        if changed:
            atomic_write_text(p, new_text)
            updated.append(item["name"])
        else:
            unchanged.append(item["name"])

    shoots_sync = None
    if sync_shoots:
        try:
            shoots_sync = sync_shoots_from_presets(
                source["presets_map"],
                shoots_file=shoots_file,
            )
        except Exception as exc:
            sys.stderr.write(f"Warning: Failed to sync CLI shoots: {exc}\n")
            shoots_sync = {"error": str(exc), "total": 0, "added": [], "updated": [], "removed": [], "unchanged": []}

    now_ts = time.time()
    state = {
        "last_sync_ts": now_ts,
        "last_sync_iso": datetime.fromtimestamp(now_ts).strftime("%Y-%m-%d %H:%M:%S"),
        "preset_count": len(source["presets_map"]),
        "updated_count": len(updated),
        "unchanged_count": len(unchanged),
        "unmarked_count": len(unmarked),
        "updated_files": updated,
        "shoots_total": shoots_sync.get("total", 0) if shoots_sync else 0,
        "configs_path": str(target_configs_path),
        "scripts_dir": str(target_scripts_dir),
    }
    try:
        save_sync_state(state, state_file=state_file)
    except Exception as exc:
        sys.stderr.write(f"Warning: Failed to save preset sync state: {exc}\n")

    return {
        "ok": True,
        "updated": updated,
        "unchanged": unchanged,
        "unmarked": unmarked,
        "preset_count": len(source["presets_map"]),
        "shoots_sync": shoots_sync,
        "configs_path": str(target_configs_path),
        "scripts_dir": str(target_scripts_dir),
        "last_sync_iso": state["last_sync_iso"],
    }


def get_launchagent_path() -> Path:
    """Return the user LaunchAgent plist path for automatic preset syncing."""
    return Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHAGENT_LABEL}.plist"


def build_launchagent_plist(
    configs_path: Path,
    scripts_dir: Path,
    script_path: Optional[Path] = None,
) -> dict:
    """
    Build a macOS LaunchAgent dictionary watching the Models directory.

    WatchPaths intentionally points to configs_path.parent (e.g. Models/) rather than
    custom_configs.json itself, because Draw Things writes custom_configs.json atomically
    via rename, which replaces the file inode and breaks single-file WatchPaths.
    """
    resolved_configs = Path(configs_path).expanduser()
    resolved_scripts = Path(scripts_dir).expanduser()
    resolved_runner = (script_path or Path(__file__)).resolve()

    return {
        "Label": LAUNCHAGENT_LABEL,
        "ProgramArguments": [
            "/usr/bin/python3",
            str(resolved_runner),
            "--sync-all",
            "--quiet",
        ],
        "WatchPaths": [str(resolved_configs.parent)],
        "EnvironmentVariables": {
            "CUSTOM_CONFIGS_PATH": str(resolved_configs),
            "DRAWTHINGS_SCRIPTS_DIR": str(resolved_scripts),
        },
        "RunAtLoad": False,
        "ThrottleInterval": 2,
        "StandardOutPath": "/tmp/drawthings-preset-sync.log",
        "StandardErrorPath": "/tmp/drawthings-preset-sync.err.log",
    }


def get_launchagent_status(plist_path: Optional[Path] = None) -> dict:
    """Inspect whether the LaunchAgent plist is installed and loaded."""
    target = Path(plist_path).expanduser() if plist_path else get_launchagent_path()
    installed = target.exists()
    watch_paths: List[str] = []

    if installed:
        try:
            with target.open("rb") as handle:
                plist_data = plistlib.load(handle)
                if isinstance(plist_data, dict):
                    wp = plist_data.get("WatchPaths")
                    if isinstance(wp, list):
                        watch_paths = [str(p) for p in wp]
        except Exception:
            pass

    loaded = installed
    if installed and sys.platform == "darwin":
        loaded = False
        try:
            uid = os.getuid()
            res = subprocess.run(
                ["launchctl", "print", f"gui/{uid}/{LAUNCHAGENT_LABEL}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            loaded = res.returncode == 0
        except Exception:
            loaded = False

    return {
        "installed": installed,
        "loaded": loaded,
        "plist_path": str(target),
        "label": LAUNCHAGENT_LABEL,
        "watch_paths": watch_paths,
    }


def install_launchagent(
    configs_path: Path,
    scripts_dir: Path,
    plist_path: Optional[Path] = None,
    script_path: Optional[Path] = None,
    run_launchctl: bool = True,
) -> dict:
    """Install and load the LaunchAgent plist for automatic preset syncing."""
    target = Path(plist_path).expanduser() if plist_path else get_launchagent_path()
    plist_data = build_launchagent_plist(
        configs_path=configs_path,
        scripts_dir=scripts_dir,
        script_path=script_path,
    )
    atomic_write_bytes(target, plistlib.dumps(plist_data))

    loaded = True
    if run_launchctl and sys.platform == "darwin":
        uid = os.getuid()
        subprocess.run(
            ["launchctl", "bootout", f"gui/{uid}", str(target)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        res = subprocess.run(
            ["launchctl", "bootstrap", f"gui/{uid}", str(target)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
        )
        if res.returncode != 0:
            fallback = subprocess.run(
                ["launchctl", "load", "-w", str(target)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=5,
            )
            loaded = fallback.returncode == 0

    return {
        "ok": True,
        "installed": True,
        "loaded": loaded,
        "plist_path": str(target),
        "watch_paths": plist_data["WatchPaths"],
        "label": LAUNCHAGENT_LABEL,
    }


def uninstall_launchagent(
    plist_path: Optional[Path] = None,
    run_launchctl: bool = True,
) -> dict:
    """Unload and remove the LaunchAgent plist."""
    target = Path(plist_path).expanduser() if plist_path else get_launchagent_path()
    if run_launchctl and sys.platform == "darwin" and target.exists():
        uid = os.getuid()
        res = subprocess.run(
            ["launchctl", "bootout", f"gui/{uid}", str(target)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        if res.returncode != 0:
            subprocess.run(
                ["launchctl", "unload", "-w", str(target)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )

    if target.exists():
        target.unlink()

    return {
        "ok": True,
        "installed": False,
        "loaded": False,
        "plist_path": str(target),
        "label": LAUNCHAGENT_LABEL,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sync Draw Things custom_configs.json presets into .js scripts.",
    )
    parser.add_argument("--sync-all", action="store_true", help="Sync all marked .js scripts")
    parser.add_argument("--sync-file", type=str, help="Sync a single .js script file")
    parser.add_argument(
        "--inject",
        action="store_true",
        help="Inject synced-presets header if markers are missing (with --sync-file)",
    )
    parser.add_argument("--configs-path", type=str, help="Override path to custom_configs.json")
    parser.add_argument("--scripts-dir", type=str, help="Override path to Draw Things Scripts dir")
    parser.add_argument("--status", action="store_true", help="Print JSON status diagnostics")
    parser.add_argument("--quiet", action="store_true", help="Suppress non-error stdout")
    args = parser.parse_args(argv)

    configs_override = Path(args.configs_path).expanduser() if args.configs_path else None
    scripts_override = Path(args.scripts_dir).expanduser() if args.scripts_dir else None

    if args.status:
        source = inspect_presets_source(configs_override)
        scripts = discover_scripts(scripts_override, presets_map=source["presets_map"])
        payload = {
            "configs_path": str(source["path"]),
            "configs_exists": source["exists"],
            "configs_valid": source["valid"],
            "configs_error": source["error"],
            "preset_count": len(source["presets_map"]),
            "scripts_dir": str(scripts_override or get_drawthings_scripts_dir()),
            "script_count": len(scripts),
            "marked_count": sum(1 for s in scripts if s["has_markers"]),
            "in_sync_count": sum(1 for s in scripts if s["in_sync"]),
            "watcher": get_launchagent_status(),
            "last_sync": load_sync_state(),
        }
        print(json.dumps(payload, indent=2))
        return 0

    if args.sync_file:
        res = sync_single_script(
            Path(args.sync_file),
            configs_path=configs_override,
            inject_if_missing=args.inject,
        )
        if not args.quiet:
            print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1

    # Default action when invoked directly or with --sync-all
    res = sync_all_scripts(scripts_dir=scripts_override, configs_path=configs_override)
    if not args.quiet:
        print(json.dumps(res, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
