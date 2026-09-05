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

---

## Usage

| Keyword | Description |
| :--- | :--- |
| `dt <prompt>` | Generate image with default settings |
| `dt-refine <prompt>` | Refine and expand prompt with LLM before generating |
| `dt-models` | Browse and select active base model |
| `dt-loras` | Browse and select active LoRA adapter |
| `dt-shoots` | Select active photoshoot preset |
| `dt-config` | View and edit workflow configuration |

---

## License

MIT
