# Draw Things CLI Alfred Workflow

[![Alfred 5](https://img.shields.io/badge/Alfred-5-blue.svg)](https://www.alfredapp.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A high-performance Alfred 5 workflow to script, prompt, configure, and generate AI images locally using [Draw Things](https://drawthings.ai/) via its command-line interface (`draw-things-cli`).

---

## Features

- **Direct Prompt Generation**: Quick trigger `dt <prompt>` to run local generation with customizable parameters.
- **Shoot Presets & Collections**: Manage and filter photoshoot styles (`dt shoot ...`).
- **Model & LoRA Pickers**: Interactive Script Filter dropdowns to browse installed models and LoRAs.
- **Prompt Refinement**: Built-in prompt expander and refiner (`dt-refine`) powered by local LLMs (e.g., Ollama).
- **Saved Presets Sync (`dt:sync`)**: Interactive dashboard to sync saved Draw Things Configuration presets (`custom_configs.json`) into your Draw Things `.js` scripts, inject the `loadPreset()` header block, copy presets/JSON, and toggle automatic macOS `launchd` background sync.
- **Settings & Config**: Full control over steps, dimensions, CFG scale, seed, negative prompts, output directory, and clipboard actions.

---

## Prerequisites

- [Alfred 5](https://www.alfredapp.com/) with Powerpack.
- [Draw Things](https://drawthings.ai/) installed with the CLI tool (`draw-things-cli`).
- Python 3.9+.

---

## Installation

1. Download [`DrawThings.alfredworkflow`](./DrawThings.alfredworkflow).
2. Double-click to import into Alfred.
3. Open the Alfred Workflow Configuration and adjust:
   - `CLI_PATH`: Path to your `draw-things-cli` binary (default: `~/.local/bin/draw-things-cli`).
   - `OUTPUT_DIR`: Directory to save generated images (default: `~/Pictures/DrawThings`).
   - `DEFAULT_MODEL`: Preferred base checkpoint.
   - `DEFAULT_STEPS`: Number of inference steps (e.g. `8` or `20`).
   - `CUSTOM_CONFIGS_PATH`: Optional override path to Draw Things `custom_configs.json` (or External Models folder).
   - `DRAWTHINGS_SCRIPTS_DIR`: Optional override path to Draw Things `Scripts/` folder.

---

## Usage

| Keyword | Description |
| :--- | :--- |
| `dt <prompt>` | Generate image with default settings |
| `dtr <prompt>` | Refine and expand prompt with LLM before generating |
| `dt:models` | Browse and select active base model |
| `dt:loras` | Browse and select active LoRA adapter |
| `dt:shoot` | Select, save, or import photoshoot preset |
| `dt:config` | View and edit workflow configuration |
| `dt:sync` | Open Saved Presets Sync dashboard (scripts, presets, LaunchAgent watcher, paths) |

### Saved Presets Sync (`dt:sync`)

Draw Things JavaScript scripts cannot read `custom_configs.json` natively. `dt:sync` keeps a `SAVED_PRESETS` block in sync across your `.js` scripts:

- **`dt:sync`**: Open the interactive dashboard (sync all marked scripts, browse scripts/presets, copy header block, toggle background `launchd` watcher, inspect/override paths). Also includes an optional Alfred Hotkey trigger you can bind in the workflow editor.
- **`dt:sync scripts [filter]`**: List `.js` files sorted by most recently modified:
  - `Enter`: Sync presets (or inject header block + `loadPreset()` if missing)
  - `Cmd + Enter`: Inject/sync and copy full updated script to clipboard
  - `Alt + Enter`: Reveal script in Finder
  - `Ctrl + Enter`: Open script in default editor
- **`dt:sync presets [filter]`**: Search saved presets from `custom_configs.json`:
  - `Enter`: Copy `const config = loadPreset("<name>");` snippet
  - `Cmd + Enter`: Copy raw Draw Things JSON config (`Cmd + L` shows Large Type)
  - `Alt + Enter`: Import preset into `alfred-drawthings` Shoot Types
- **`dt:sync paths [configs|scripts <path>]`**: Inspect or override `custom_configs.json` and `Scripts/` paths (use `reset` to revert to defaults).
- **Background Auto-Sync (`launchd`)**: Toggling the watcher ON installs `~/Library/LaunchAgents/com.antigravity.drawthings.preset-sync.plist` watching your Draw Things `Models/` folder (`WatchPaths` on the parent directory so atomic saves are detected reliably) and automatically runs `src/preset_sync.py --sync-all --quiet` whenever you save a preset in Draw Things.

Inside any Draw Things `.js` script, use the injected header block like:

```js
const config = loadPreset("My Preset Name", { seed: -1 });
pipeline.run({ configuration: config, prompt: pipeline.prompts.prompt });
```

---

## License

MIT
