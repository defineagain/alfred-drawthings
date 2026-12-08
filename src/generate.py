#!/usr/bin/env python3
"""
Generate images via Draw Things CLI for Alfred Workflow.
Parses prompt text, applies Shoot Type presets and LLM prompt refinement if requested/enabled,
invokes draw-things-cli generate with LoRA support, and handles post-generation actions.
Includes automatic model & LoRA architecture compatibility checks to prevent Metal GPU crashes.
"""

import sys
import os
import re
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import load_config, find_cli_path, get_drawthings_models_dir, CONFIG_DIR
from refine import refine_prompt
from shoots import get_active_shoot, get_shoot_by_id


LOG_FILE = CONFIG_DIR / "last_run.log"


def log(msg: str):
    """Log message to stderr and last_run.log file."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    formatted = f"[{timestamp}] {msg}\n"
    sys.stderr.write(formatted)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(formatted)
    except Exception:
        pass


def notify_macos(title: str, message: str):
    """Send desktop notification via AppleScript."""
    clean_title = title.replace('\\', '\\\\').replace('"', '\\"')
    clean_msg = message.replace('\\', '\\\\').replace('"', '\\"')
    cmd = [
        "osascript",
        "-e",
        f'display notification "{clean_msg}" with title "{clean_title}"'
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    except Exception as e:
        log(f"Failed to send osascript notification: {e}")


def clean_prompt_text(text: str) -> str:
    """Clean markdown bold/header formatting to ensure draw-things-cli receives valid plain text."""
    if not text:
        return ""
    clean = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    clean = re.sub(r"\*\*([^*]+)\*\*", r"\1", clean)
    clean = re.sub(r"\*([^*]+)\*", r"\1", clean)
    clean = re.sub(r"__([^_]+)__", r"\1", clean)
    return clean.strip()


def find_lora_version(lora_filename: str, model_filename: str) -> str:
    """Find or infer the LoRA model version architecture string required by draw-things-cli."""
    models_dir = get_drawthings_models_dir()
    custom_lora_file = models_dir / "custom_lora.json"
    if custom_lora_file.exists():
        try:
            with open(custom_lora_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    if item.get("file") == lora_filename and item.get("version"):
                        return item["version"]
        except Exception:
            pass

    # Fallback inference from filenames
    m_lower = model_filename.lower()
    l_lower = lora_filename.lower()

    if "z_image" in m_lower or "zit" in m_lower or "z_image" in l_lower or "zit" in l_lower:
        return "z_image"
    elif "flux_2" in m_lower or "klein" in m_lower:
        return "flux2_9b"
    elif "flux" in m_lower or "flux1" in l_lower:
        return "flux1"
    elif "krea" in m_lower or "krea" in l_lower:
        return "krea_2"
    elif "sdxl" in m_lower or "xl" in l_lower:
        return "sdxl"

    return "z_image"


def check_and_fix_model_lora_compatibility(model_filename: str, lora_filename: str) -> tuple:
    """
    Ensure base model architecture and LoRA architecture match.
    If mismatched (e.g. Krea 2 LoRA on Z-Image model), either switch to compatible base model
    or disable LoRA for this run to prevent Metal C++ depalettize crashes.
    """
    if not lora_filename or lora_filename.lower() == "none":
        return model_filename, "none", ""

    lora_ver = find_lora_version(lora_filename, model_filename)
    m_lower = model_filename.lower()

    model_arch = "z_image"
    if "krea" in m_lower:
        model_arch = "krea_2"
    elif "flux_2" in m_lower or "klein" in m_lower:
        model_arch = "flux2_9b"
    elif "flux" in m_lower:
        model_arch = "flux1"
    elif "sdxl" in m_lower or "xl" in m_lower:
        model_arch = "sdxl"

    if lora_ver != model_arch:
        if lora_ver == "krea_2" and model_arch == "z_image":
            log(f"Architecture Alignment: LoRA '{lora_filename}' is Krea 2. Switching base model to 'krea_2_turbo_q8p.ckpt'.")
            return "krea_2_turbo_q8p.ckpt", lora_filename, "krea_2"
        else:
            log(f"Architecture Mismatch Warning: LoRA '{lora_filename}' ({lora_ver}) incompatible with model '{model_filename}' ({model_arch}). Disabling LoRA for this run.")
            return model_filename, "none", lora_ver

    return model_filename, lora_filename, lora_ver


def parse_prompt_args(raw_input: str, config: dict):
    """
    Parse raw prompt string into prompt text and parameter overrides.
    Supports inline flags: --shoot, --steps, --width, --height, -m, --lora, --lora-weight, --refine, etc.
    """
    tokens = raw_input.strip().split()
    prompt_words = []

    active_shoot = get_active_shoot()

    model = config.get("default_model", active_shoot.get("model", "z_image_turbo_1.0_q8p.ckpt"))
    lora = config.get("default_lora", active_shoot.get("lora", "mystic_z_lora_f16.ckpt"))

    try:
        lora_weight = float(config.get("default_lora_weight", active_shoot.get("lora_weight", 1.0)))
    except (ValueError, TypeError):
        lora_weight = 1.0

    # Resolve multi-LoRA list (respecting single-LoRA overrides via dt:loras if different)
    raw_loras = config.get("default_loras")
    if not isinstance(raw_loras, list):
        raw_loras = active_shoot.get("loras")
    loras = []
    if isinstance(raw_loras, list) and raw_loras:
        first_file = raw_loras[0].get("file", "") if isinstance(raw_loras[0], dict) else str(raw_loras[0])
        if not lora or lora.lower() == "none":
            loras = []
        elif first_file == lora:
            for item in raw_loras:
                if isinstance(item, dict) and item.get("file") and str(item["file"]).lower() != "none":
                    loras.append({
                        "file": str(item["file"]),
                        "weight": float(item.get("weight", 1.0)),
                    })
                elif isinstance(item, str) and item.strip() and item.strip().lower() != "none":
                    loras.append({"file": item.strip(), "weight": 1.0})
            if loras:
                loras[0]["weight"] = lora_weight
        else:
            loras = [{"file": lora, "weight": lora_weight}]
    elif lora and lora.lower() != "none":
        loras = [{"file": lora, "weight": lora_weight}]

    raw_shift = config.get("default_shift", active_shoot.get("shift", ""))
    shift = None
    if raw_shift not in (None, ""):
        try:
            shift = float(raw_shift)
        except (ValueError, TypeError):
            shift = None

    try:
        steps = int(config.get("default_steps", active_shoot.get("steps", 8)))
    except (ValueError, TypeError):
        steps = 8

    try:
        width = int(config.get("default_width", active_shoot.get("width", 1024)))
    except (ValueError, TypeError):
        width = 1024

    try:
        height = int(config.get("default_height", active_shoot.get("height", 1024)))
    except (ValueError, TypeError):
        height = 1024

    try:
        cfg = float(config.get("default_cfg", active_shoot.get("cfg", 1.0)))
    except (ValueError, TypeError):
        cfg = 1.0

    try:
        seed = int(config.get("default_seed", -1))
    except (ValueError, TypeError):
        seed = -1

    try:
        strength = float(config.get("default_strength", 1.0))
    except (ValueError, TypeError):
        strength = 1.0

    refine_mode = config.get("refine_mode", active_shoot.get("refine_mode", "unified"))
    negative_prompt = config.get("negative_prompt", "")
    cloud_compute = str(config.get("cloud_compute", "false")).lower() in ("true", "1", "yes")
    should_refine = str(config.get("auto_refine", active_shoot.get("auto_refine", "false"))).lower() in ("true", "1", "yes")
    image_input = ""
    prompt_anchor = active_shoot.get("prompt_anchor", "")
    shoot_name = active_shoot.get("name", "Default Shoot")

    i = 0
    while i < len(tokens):
        token = tokens[i]
        # Shoot type override
        if token in ("--shoot", "-s", "--preset") and i + 1 < len(tokens):
            shoot_obj = get_shoot_by_id(tokens[i + 1])
            shoot_name = shoot_obj.get("name", tokens[i + 1])
            model = shoot_obj.get("model", model)
            lora = shoot_obj.get("lora", "none")
            lora_weight = float(shoot_obj.get("lora_weight", 1.0))
            shoot_loras = shoot_obj.get("loras")
            if isinstance(shoot_loras, list) and shoot_loras:
                loras = [
                    {"file": str(item["file"]), "weight": float(item.get("weight", 1.0))}
                    for item in shoot_loras
                    if isinstance(item, dict) and item.get("file") and str(item["file"]).lower() != "none"
                ]
            elif lora and lora.lower() != "none":
                loras = [{"file": lora, "weight": lora_weight}]
            else:
                loras = []
            if shoot_obj.get("shift") not in (None, ""):
                try:
                    shift = float(shoot_obj["shift"])
                except (ValueError, TypeError):
                    shift = None
            else:
                shift = None
            width = int(shoot_obj.get("width", width))
            height = int(shoot_obj.get("height", height))
            steps = int(shoot_obj.get("steps", steps))
            cfg = float(shoot_obj.get("cfg", cfg))
            refine_mode = shoot_obj.get("refine_mode", refine_mode)
            should_refine = str(shoot_obj.get("auto_refine", "true")).lower() in ("true", "1", "yes")
            prompt_anchor = shoot_obj.get("prompt_anchor", "")
            i += 2
        elif token in ("-m", "--model") and i + 1 < len(tokens):
            model = tokens[i + 1]
            i += 2
        elif token == "--lora" and i + 1 < len(tokens):
            lora = tokens[i + 1]
            loras = [] if lora.lower() == "none" else [{"file": lora, "weight": lora_weight}]
            i += 2
        elif token in ("--lora-weight", "--weight") and i + 1 < len(tokens):
            try:
                lora_weight = float(tokens[i + 1])
                if loras:
                    loras[0]["weight"] = lora_weight
            except ValueError:
                pass
            i += 2
        elif token in ("--no-lora", "--disable-lora"):
            lora = "none"
            loras = []
            i += 1
        elif token in ("--refine", "-r", "--force-refine"):
            should_refine = True
            i += 1
        elif token in ("--no-refine", "--raw"):
            should_refine = False
            i += 1
        elif token == "--steps" and i + 1 < len(tokens):
            try:
                steps = int(tokens[i + 1])
            except ValueError:
                pass
            i += 2
        elif token == "--width" and i + 1 < len(tokens):
            try:
                width = int(tokens[i + 1])
            except ValueError:
                pass
            i += 2
        elif token == "--height" and i + 1 < len(tokens):
            try:
                height = int(tokens[i + 1])
            except ValueError:
                pass
            i += 2
        elif token in ("--cfg", "--guidance") and i + 1 < len(tokens):
            try:
                cfg = float(tokens[i + 1])
            except ValueError:
                pass
            i += 2
        elif token in ("-s", "--seed") and i + 1 < len(tokens):
            try:
                seed = int(tokens[i + 1])
            except ValueError:
                pass
            i += 2
        elif token == "--strength" and i + 1 < len(tokens):
            try:
                strength = float(tokens[i + 1])
            except ValueError:
                pass
            i += 2
        elif token == "--negative-prompt" and i + 1 < len(tokens):
            negative_prompt = tokens[i + 1]
            i += 2
        elif token == "--image" and i + 1 < len(tokens):
            image_input = tokens[i + 1]
            i += 2
        elif token == "--cloud":
            cloud_compute = True
            i += 1
        elif token == "--local":
            cloud_compute = False
            i += 1
        else:
            prompt_words.append(token)
            i += 1

    prompt_text = " ".join(prompt_words)

    return {
        "prompt": prompt_text,
        "shoot_name": shoot_name,
        "model": model,
        "lora": lora,
        "lora_weight": lora_weight,
        "loras": loras,
        "steps": steps,
        "width": width,
        "height": height,
        "cfg": cfg,
        "shift": shift,
        "seed": seed,
        "strength": strength,
        "refine_mode": refine_mode,
        "prompt_anchor": prompt_anchor,
        "negative_prompt": negative_prompt,
        "image_input": image_input,
        "cloud_compute": cloud_compute,
        "should_refine": should_refine,
    }


def copy_image_to_clipboard(image_path: str):
    """Copy PNG image to macOS system clipboard using AppleScript."""
    cmd = [
        "osascript",
        "-e",
        f'set the clipboard to (read (POSIX file "{image_path}") as «class PNGf»)'
    ]
    try:
        subprocess.run(cmd, check=True)
        log("Copied image to clipboard.")
    except Exception as e:
        log(f"Failed to copy to clipboard: {e}")


def main():
    log("=== Draw Things Generation Started ===")
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        err_msg = "Error: No prompt provided."
        log(err_msg)
        notify_macos("Draw Things Error", err_msg)
        print(err_msg)
        sys.exit(1)

    raw_input = " ".join(sys.argv[1:])
    log(f"Raw Input: {raw_input}")
    config = load_config()

    cli_path = config.get("cli_path") or find_cli_path()
    log(f"Resolved CLI Path: {cli_path}")

    if not os.path.exists(cli_path):
        err_msg = f"draw-things-cli binary not found at '{cli_path}'. Install via Homebrew or set CLI_PATH."
        log(err_msg)
        notify_macos("Draw Things Error", err_msg)
        print(err_msg)
        sys.exit(1)

    params = parse_prompt_args(raw_input, config)
    if not params["prompt"]:
        err_msg = "Error: Prompt text is empty."
        log(err_msg)
        notify_macos("Draw Things Error", err_msg)
        print(err_msg)
        sys.exit(1)

    final_prompt = params["prompt"]

    # Check & fix Model/LoRA architecture compatibility across all configured LoRAs
    raw_loras = params.get("loras") or []
    validated_loras = []
    for item in raw_loras:
        l_file = item.get("file", "none")
        l_weight = float(item.get("weight", 1.0))
        if not l_file or l_file.lower() == "none":
            continue
        aligned_model, aligned_lora, aligned_ver = check_and_fix_model_lora_compatibility(params["model"], l_file)
        params["model"] = aligned_model
        if aligned_lora and aligned_lora.lower() != "none":
            validated_loras.append({
                "file": aligned_lora,
                "weight": l_weight,
                "version": aligned_ver,
            })

    if validated_loras:
        params["lora"] = validated_loras[0]["file"]
        params["lora_weight"] = validated_loras[0]["weight"]
    else:
        params["lora"] = "none"
    params["loras"] = validated_loras

    # 1. LLM Prompt Refinement if requested/enabled
    if params["should_refine"]:
        short_p = (params["prompt"][:30] + "...") if len(params["prompt"]) > 30 else params["prompt"]
        notify_macos("Draw Things AI Refiner", f"🧠 Refining prompt via {params['refine_mode'].capitalize()} LLM for: '{short_p}'...")
        log(f"Starting LLM Prompt Refinement ({params['refine_mode']} mode) for shoot '{params['shoot_name']}'...")
        refine_start = time.time()

        # Augment prompt with shoot style anchor if available
        prompt_to_refine = params["prompt"]
        if params.get("prompt_anchor"):
            prompt_to_refine = f"{params['prompt']}. Style & Set Notes: {params['prompt_anchor']}"

        refined_text = refine_prompt(prompt_to_refine, config, mode=params["refine_mode"])
        refine_elapsed = round(time.time() - refine_start, 1)
        log(f"LLM Prompt Refinement completed in {refine_elapsed}s:\n{refined_text}\n")
        final_prompt = clean_prompt_text(refined_text)

    # 2. Instant start notification for inference
    short_final = (params["prompt"][:25] + "...") if len(params["prompt"]) > 25 else params["prompt"]
    if len(params.get("loras") or []) > 1:
        lora_info = f" + {len(params['loras'])} LoRAs"
    elif params["lora"] and params["lora"].lower() != "none":
        lora_info = f" + LoRA ({params['lora_weight']})"
    else:
        lora_info = ""
    refine_tag = " [Refined]" if params["should_refine"] else ""
    notify_macos("Draw Things AI Generator", f"🎬 [{params['shoot_name']}] {short_final}{refine_tag} ({params['steps']} steps{lora_info})")

    # Ensure output directory
    out_dir_str = config.get("output_dir", "~/Pictures/DrawThings")
    output_dir = Path(os.path.expanduser(out_dir_str))
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        log(f"Could not create '{output_dir}': {e}. Falling back to ~/Downloads")
        output_dir = Path.home() / "Downloads"
        output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    sanitized_prompt = re.sub(r"[^\w\-_]", "_", params["prompt"][:25]).strip("_")
    filename = f"DT_{timestamp}_{sanitized_prompt}.png"
    output_path = str(output_dir / filename)

    # Build command
    cmd = [
        cli_path, "generate",
        "--prompt", final_prompt,
        "--output", output_path,
        "--steps", str(params["steps"]),
        "--width", str(params["width"]),
        "--height", str(params["height"]),
        "--cfg", str(params["cfg"]),
    ]

    if params["model"]:
        cmd.extend(["--model", params["model"]])

    # Add LoRAs / shift via --config-json if active
    extra_config = {}
    if params.get("loras"):
        extra_config["loras"] = params["loras"]
    if params.get("shift") is not None:
        extra_config["shift"] = params["shift"]
    if extra_config:
        cmd.extend(["--config-json", json.dumps(extra_config)])

    if params["negative_prompt"]:
        cmd.extend(["--negative-prompt", params["negative_prompt"]])

    if params["seed"] >= 0:
        cmd.extend(["--seed", str(params["seed"])])

    if params["image_input"]:
        cmd.extend(["--image", params["image_input"], "--strength", str(params["strength"])])

    if params["cloud_compute"]:
        cmd.append("--cloud-compute")

    log(f"Executing CLI Command: {' '.join(cmd)}")

    start_time = time.time()
    try:
        # Prepare environment with homebrew/local PATH
        env = os.environ.copy()
        env["PATH"] = f"{Path.home()}/.local/bin:/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")

        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, check=True)
        elapsed = round(time.time() - start_time, 1)
        log(f"CLI stdout: {res.stdout.strip()}")
    except subprocess.CalledProcessError as e:
        err_output = e.stderr.strip() or e.stdout.strip() or str(e)
        log(f"CLI Error Output: {err_output}")
        notify_macos("Draw Things Generation Failed", f"Error: {err_output[:100]}")
        print(f"Error: {err_output}")
        sys.exit(1)
    except Exception as e:
        err_output = str(e)
        log(f"Unexpected Execution Error: {err_output}")
        notify_macos("Draw Things Generation Failed", f"Error: {err_output[:100]}")
        print(f"Error: {err_output}")
        sys.exit(1)

    if not os.path.exists(output_path):
        err_msg = f"Generation reported success but output image missing at '{output_path}'"
        log(err_msg)
        notify_macos("Draw Things Error", err_msg)
        print(err_msg)
        sys.exit(1)

    log(f"Successfully generated image in {elapsed}s: {output_path}")

    # Post-generation actions
    open_after = str(config.get("open_after", "true")).lower() in ("true", "1", "yes")
    if open_after:
        try:
            subprocess.run(["open", output_path], check=False)
            log(f"Opened image in Preview: {output_path}")
        except Exception as e:
            log(f"Failed to open image: {e}")

    copy_to_clip = str(config.get("copy_to_clipboard", "false")).lower() in ("true", "1", "yes")
    if copy_to_clip:
        copy_image_to_clipboard(output_path)

    success_message = f"🎬 [{params['shoot_name']}] Generated in {elapsed}s!\nSaved to: {filename}"
    notify_macos("Draw Things Generation Complete", success_message)
    print(success_message)


if __name__ == "__main__":
    main()
