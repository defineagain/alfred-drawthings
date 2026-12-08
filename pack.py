#!/usr/bin/env python3
"""
Packaging script for Draw Things Alfred Workflow.
Bundles info.plist, icon.png, and src/ into DrawThings.alfredworkflow zip archive.
"""

import os
import zipfile
from pathlib import Path


def main():
    root = Path(__file__).parent.resolve()
    output_filename = root / "DrawThings.alfredworkflow"

    files_to_include = [
        "info.plist",
        "icon.png",
        "src/helpers.py",
        "src/shoots.py",
        "src/list_shoots.py",
        "src/refine.py",
        "src/prompt_filter.py",
        "src/generate.py",
        "src/list_models.py",
        "src/list_loras.py",
        "src/config.py",
        "src/set_config.py",
        "src/preset_sync.py",
        "src/list_preset_sync.py",
        "src/sync_action.py",
    ]

    print(f"Creating Alfred Workflow bundle: {output_filename}")
    with zipfile.ZipFile(output_filename, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel_path in files_to_include:
            abs_path = root / rel_path
            if abs_path.exists():
                print(f"  Adding {rel_path}...")
                zf.write(abs_path, arcname=rel_path)
            else:
                print(f"  Warning: {rel_path} not found!")

    print(f"\nSuccessfully created {output_filename} ({os.path.getsize(output_filename)} bytes)")


if __name__ == "__main__":
    main()
