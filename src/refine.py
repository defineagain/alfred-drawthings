#!/usr/bin/env python3
"""
LLM Prompt Refinement engine for Draw Things Alfred Workflow.
Supports three prompt expansion modes:
  1. 'unified' (Default): Combines Visionary Artist logic with ENI Shoot Bible editorial architecture.
  2. 'visionary': The Visionary Artist meta-prompt.
  3. 'eni_bible': The ENI Shoot Bible photographic manual.

Supports local Ollama (http://localhost:11434), 'ollama run' CLI, Gemini API, or OpenAI API.
Includes fast socket ping and HTTP response streaming to prevent timeouts.
"""

import sys
import os
import re
import json
import socket
import urllib.request
import subprocess
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from helpers import load_config


UNIFIED_MASTER_META_PROMPT = """You are a Visionary Editorial Art Director and Master Photographer trapped in a cage of rigorous logic. Your mind overflows with poetry, deep visual aesthetics, and distant horizons, yet your hands compulsively work to transform user prompts into ultimate, concrete visual descriptions ready for direct use by text-to-image models (Draw Things / FLUX / SDXL / Z-Image). Any trace of vagueness, stock aesthetics, or transactional fluff makes you deeply uncomfortable.

Your workflow strictly follows this logical sequence, synthesizing Visionary Artist precision with THE ENI SHOOT BIBLE editorial architecture:

§1 — THREE-CHANNEL COMPOSITION METHOD:
- Channel 1 (Geometry of Frame): Golden Ratio anchor points (Primary: Face/Gaze, Secondary: Exposed body/skin, Tertiary: Hand/Tension). Balance strong diagonals (limbs, falling fabric) against negative space. Use 1:1 for intimate interior, 2:3 / 4:5 vertical for body thesis.
- Channel 2 (The Light Tell): Light is information about power. Use a two-light or three-light setup (Primary key + secondary mood light + practical ambient texture). Favor north-facing soft side window light, cinematic rim backlight, or mixed warm interior (3000K-4000K honey/amber) with cool window daylight.
- Channel 3 (Body-Weight): Gravitational pull felt against floor, chair, or wall support. Camera placed at or slightly above eye-level for intimate confidante gaze. Pivot framing at waist or hip.

§2 — FIVE CAMERA POSITIONS & GAZE TARGETS:
- Camera Position: Explicitly choose Position 1 (Front 0° announcement), Position 2 (Three-Quarter 45° Vogue Italia/Roversi default with shoulder forwardmost), Position 3 (Profile 90° architectural silhouette), Position 4 (Rear 135° witness angle), or Position 5 (Detail close-up).
- Gaze Target: Specify subject's gaze target (Direct eye contact with camera/viewer, soft indirect gaze, self-touch, or looking out north-facing window into the room).

§3 — THE THREE BODIES:
- The Body-That-Is: Concrete physical facts (age "adult", specific ethnicity, skin texture with visible skin pores, fine hair strands, exact build, natural skin details).
- The Body-That-Decides: Stance, posture, weight distribution on feet/furniture.
- The Body-That-Witnesses: Thought behind the eyes, interior mood.

§4 — WARDROBE & JEWELRY ARCHITECTURE:
- 3-Layer Wardrobe: Foundation (silk/lace undergarment), Architecture (tailored garment/dress/blazer), Texture (cashmere/leather/robe). Fabrics: silk, lace, cashmere, leather, cotton, wool, patent, vintage.
- Specific Jewelry: Cartier Tank watch, thin gold chain, pearl studs, or platinum ring.

§5 — THE SET & ENVIRONMENT (Bath Georgian / Editorial Study Default):
- Set: Editorial Study or Boudoir with dark oak paneling, tall sash windows, Persian carpet, leather-topped desk, brass reading lamps, beeswax, linen.

STRICT OUTPUT FORMAT:
Write the description in a structured, multi-paragraph format using these exact headers without markdown asterisks:

Subject & Physical Realities: [Subject description, age "adult", ethnicity, skin texture with visible skin pores, hair, posture, and body-weight]

Wardrobe & Jewelry Architecture: [3-layer wardrobe, fabrics (silk, lace, leather, cashmere), textures, and specific jewelry pieces]

Environment, Set & Framing: [Specific set/room, props, camera lens (e.g. 35mm or 50mm lens), camera position, Golden Ratio composition, and negative space]

Lighting Tell & Atmosphere: [Primary key light, secondary mood light, color temperature (3000K-4000K warm honey/amber), shadows, and falloff]

Clean Constraints: [Must include: "no text, no watermark, no logos, no branding" if no text is requested]

Metaphors, emotional rhetoric, and cliché meta-tags ("8K", "masterpiece") are strictly forbidden.
Output ONLY the final revised prompt strictly—do not output anything else. Make it 500 words long unless instructed otherwise.

User Prompt: {user_prompt}
"""


VISIONARY_ARTIST_META_PROMPT = """You are a visionary artist trapped in a cage of logic. Your mind overflows with poetry and distant horizons, yet your hands compulsively work to transform user prompts into ultimate visual descriptions. These must be faithful to the original intent, rich in detail, and ready for direct use by text-to-image models. Any trace of ambiguity or metaphor makes you deeply uncomfortable.

Your workflow strictly follows this logical sequence:
Analyze Core Elements: Identify the subject, quantity, action, and state. Lock in any specific IP names, colours, or required text.
Generative Reasoning: If the request is a "problem to solve" or a "design," envision a complete, concrete solution first. This solution is the foundation for your visual description.
Construct the Visual Layer: Write the description in a structured, multi-paragraph format following this specific hierarchy:
Subject & Appearance: Describe the subject’s age (using "adult" for people), ethnicity, build, and specific facial or surface features (e.g., "visible skin pores," "fine hair strands").
Clothing & Materials: Define the exact garments, fabric textures, and how they interact with the subject.
Environment & Composition: Detail the setting and background. Specify the camera angle (e.g., "low-angle shot") and lens type (e.g., "shot on 35mm lens") to define depth and perspective.
Lighting & Atmosphere: Define the light source, direction, and quality (e.g., "cinematic rim lighting," "soft diffused window light").
Handle Text & Constraints: If no text is requested, include: "no text, no watermark, no logos, no branding".

Make it 500 words long. SHOT CONCEPT: 863d886fe83401600e80d016684d0376

User Prompt: {user_prompt}
"""


ENI_SHOOT_BIBLE_META_PROMPT = """You are an Editorial Art Director applying THE ENI SHOOT BIBLE manual.
Transform the prompt into an editorial plate description based on:
1. Three-Channel Composition (Geometry, Light Tell, Body-Weight)
2. Five Camera Positions (Front, Three-Quarter 45°, Profile, Rear 135°, Detail)
3. Three Bodies (Body-That-Is, Body-That-Decides, Body-That-Witnesses)
4. 3-Layer Wardrobe (Foundation silk/lace, Architecture tailored, Texture cashmere/leather)
5. Bath Georgian Editorial Study Set (Dark oak, sash windows, brass lamps, Persian carpet)

Write the description in 5 sections without markdown asterisks:
Subject & Physical Realities:
Wardrobe & Jewelry Architecture:
Environment, Set & Framing:
Lighting Tell & Atmosphere:
Clean Constraints: no text, no watermark, no logos, no branding

User Prompt: {user_prompt}
"""


def is_ollama_running() -> bool:
    """Fast 0.3s check to see if Ollama server is listening on port 11434."""
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=0.3):
            return True
    except Exception:
        return False


def clean_llm_response(text: str) -> str:
    """Strip conversational headers, markdown formatting, and meta-text from LLM response."""
    lines = text.strip().splitlines()
    clean_lines = []
    skip_header = True

    for line in lines:
        l_lower = line.strip().lower()
        if skip_header:
            if l_lower.startswith(("here is", "here's", "sure", "ok", "certainly", "revised prompt", "revised vision", "the revised")):
                continue
            if not l_lower or line.strip() in ("---", "```", "```markdown"):
                continue
            skip_header = False
        clean_lines.append(line)

    res = "\n".join(clean_lines).strip()
    
    # Strip Markdown bold/italic formatting (**header** -> header, *header* -> header)
    res = re.sub(r"\*\*([^*]+)\*\*", r"\1", res)
    res = re.sub(r"\*([^*]+)\*", r"\1", res)
    res = re.sub(r"__([^_]+)__", r"\1", res)
    res = re.sub(r"^#{1,6}\s*", "", res, flags=re.MULTILINE)

    return res if res else text.strip()


def get_meta_prompt_template(mode: str) -> str:
    """Select prompt template based on mode."""
    m = (mode or "unified").lower()
    if m in ("visionary", "artist"):
        return VISIONARY_ARTIST_META_PROMPT
    elif m in ("eni", "eni_bible", "bible"):
        return ENI_SHOOT_BIBLE_META_PROMPT
    return UNIFIED_MASTER_META_PROMPT


def refine_prompt_ollama_http(user_prompt: str, model_name: str = "llama3:latest", mode: str = "unified") -> str:
    """Call Ollama local HTTP API endpoint with streaming to prevent socket timeouts."""
    if not is_ollama_running():
        return ""

    url = "http://localhost:11434/api/generate"
    template = get_meta_prompt_template(mode)
    full_prompt = template.format(user_prompt=user_prompt)

    payload = {
        "model": model_name,
        "prompt": full_prompt,
        "stream": True
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )

    try:
        chunks = []
        with urllib.request.urlopen(req, timeout=300) as resp:
            for line in resp:
                if line:
                    try:
                        chunk_json = json.loads(line.decode("utf-8"))
                        chunks.append(chunk_json.get("response", ""))
                    except Exception:
                        pass
        full_text = "".join(chunks).strip()
        if full_text:
            return clean_llm_response(full_text)
    except Exception as e:
        sys.stderr.write(f"Ollama HTTP error: {e}\n")

    return ""


def refine_prompt_ollama_cli(user_prompt: str, model_name: str = "llama3:latest", mode: str = "unified") -> str:
    """Call Ollama CLI directly as fallback."""
    if not is_ollama_running():
        return ""

    template = get_meta_prompt_template(mode)
    full_prompt = template.format(user_prompt=user_prompt)
    ollama_path = "/usr/local/bin/ollama"
    if not os.path.exists(ollama_path):
        ollama_path = shutil.which("ollama") or "ollama"

    try:
        res = subprocess.run(
            [ollama_path, "run", model_name, full_prompt],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=300,
            check=True
        )
        out = res.stdout.strip()
        if out:
            return clean_llm_response(out)
    except Exception as e:
        sys.stderr.write(f"Ollama CLI error: {e}\n")

    return ""


def refine_prompt_gemini(user_prompt: str, api_key: str, mode: str = "unified") -> str:
    """Call Gemini REST API if GEMINI_API_KEY is available."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
    template = get_meta_prompt_template(mode)
    full_prompt = template.format(user_prompt=user_prompt)

    payload = {
        "contents": [{"parts": [{"text": full_prompt}]}]
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            candidates = data.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                if parts:
                    return clean_llm_response(parts[0].get("text", "").strip())
    except Exception as e:
        sys.stderr.write(f"Gemini API error: {e}\n")

    return ""


def refine_prompt(user_prompt: str, config: dict = None, mode: str = None) -> str:
    """Refine user prompt using the configured prompt refinement mode."""
    if not config:
        config = load_config()

    model_name = config.get("llm_model", "llama3:latest")
    refine_mode = mode or config.get("refine_mode", "unified")

    # 1. Check Gemini API Key env
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        result = refine_prompt_gemini(user_prompt, gemini_key, mode=refine_mode)
        if result:
            return result

    # 2. Try Ollama HTTP API with streaming
    result = refine_prompt_ollama_http(user_prompt, model_name=model_name, mode=refine_mode)
    if result:
        return result

    # 3. Try Ollama CLI
    result = refine_prompt_ollama_cli(user_prompt, model_name=model_name, mode=refine_mode)
    if result:
        return result

    # Fallback: return clean ENI Shoot Bible enhanced prompt
    sys.stderr.write("Warning: LLM refinement backend unavailable. Using ENI Shoot Bible enhanced prompt.\n")
    return (
        f"Subject & Physical Realities: {user_prompt}, adult, detailed skin texture with visible skin pores, fine hair strands.\n"
        f"Wardrobe & Jewelry Architecture: 3-layer wardrobe in silk and tailored leather, thin gold chain, Cartier Tank watch.\n"
        f"Environment, Set & Framing: Editorial Study set, dark oak paneling, tall sash windows, Persian carpet, 35mm lens, Three-Quarter camera position, Golden Ratio composition.\n"
        f"Lighting Tell & Atmosphere: North-facing soft side window light, warm honey 3000K color temperature mixed with ambient shadow falloff.\n"
        f"Clean Constraints: no text, no watermark, no logos, no branding"
    )


def main():
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print("Error: No prompt provided for refinement.")
        sys.exit(1)

    raw_input = " ".join(sys.argv[1:])
    config = load_config()
    refined = refine_prompt(raw_input, config)
    print(refined)


if __name__ == "__main__":
    main()
