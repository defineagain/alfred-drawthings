#!/usr/bin/env python3
"""
List Draw Things models for Alfred Script Filter.
Allows searching downloaded and available models and selecting one as default.
"""

import sys
import json
import subprocess
import re
from helpers import load_config, alfred_output, alfred_error_item


def parse_models_list(cli_path: str, downloaded_only: bool = True) -> list:
    """Execute CLI to list models and parse output into structured list."""
    cmd = [cli_path, "models", "list"]
    if downloaded_only:
        cmd.append("--downloaded-only")

    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        lines = res.stdout.strip().splitlines()
    except Exception as e:
        sys.stderr.write(f"Error listing models: {e}\n")
        return []

    models = []
    header_found = False

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("Models directory:"):
            continue

        if stripped.startswith("MODEL"):
            header_found = True
            continue

        if stripped.startswith("----") or stripped.startswith("===="):
            continue

        # If line contains model ID (ends with .ckpt or contains .ckpt / valid ID)
        if header_found or ".ckpt" in stripped or " " in stripped:
            parts = re.split(r"\s{2,}", stripped)
            if len(parts) >= 2:
                model_id = parts[0].strip()
                model_name = parts[1].strip()
                source = parts[2].strip() if len(parts) > 2 else "official"
                downloaded = parts[3].strip() if len(parts) > 3 else ("yes" if downloaded_only else "unknown")
                hf_repo = parts[4].strip() if len(parts) > 4 else ""

                # Avoid duplicate model IDs
                if not any(m["id"] == model_id for m in models):
                    models.append({
                        "id": model_id,
                        "name": model_name,
                        "source": source,
                        "downloaded": downloaded,
                        "hf_repo": hf_repo
                    })

    return models


def main():
    config = load_config()
    cli_path = config.get("cli_path")
    current_model = config.get("default_model", "")

    query = sys.argv[1].strip().lower() if len(sys.argv) > 1 else ""

    # Check if query requests all models vs downloaded
    downloaded_only = True
    if "--all" in query:
        downloaded_only = False
        query = query.replace("--all", "").strip()

    models = parse_models_list(cli_path, downloaded_only=downloaded_only)

    if not models and downloaded_only:
        # Fallback to listing all models if none are downloaded
        models = parse_models_list(cli_path, downloaded_only=False)

    items = []

    for m in models:
        # Search filter
        if query:
            match = (query in m["id"].lower() or query in m["name"].lower() or query in m["hf_repo"].lower())
            if not match:
                continue

        is_active = (m["id"] == current_model or m["name"] == current_model)
        active_prefix = "★ [ACTIVE] " if is_active else ""

        subtitle = f"{active_prefix}ID: {m['id']} | Source: {m['source']} | Downloaded: {m['downloaded']}"
        if m["hf_repo"] and m["hf_repo"] != "-":
            subtitle += f" | HF: {m['hf_repo']}"

        item = {
            "title": f"{active_prefix}{m['name']}",
            "subtitle": subtitle,
            "arg": json.dumps({"action": "set_model", "value": m["id"], "name": m["name"]}),
            "autocomplete": m["name"],
            "variables": {
                "action": "set_model",
                "model_id": m["id"],
                "model_name": m["name"]
            },
            "icon": {"path": "icon.png"}
        }

        if is_active:
            items.insert(0, item)
        else:
            items.append(item)

    if not items:
        items.append({
            "title": f"No models found matching '{query}'",
            "subtitle": "Try 'dt:models --all' to list all remote/available models.",
            "valid": False,
            "icon": {"path": "icon.png"}
        })

    alfred_output(items)


if __name__ == "__main__":
    main()
