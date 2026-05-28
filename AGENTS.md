# AGENTS.md

> Instructions for AI coding agents (Claude Code, Cursor, Aider, Continue, GitHub Copilot Workspace, custom LangGraph/AutoGen workers…) that want to **invoke `bonsai-cli` as a tool** on behalf of a user.

---

## What this tool is

`bonsai-cli` is a single Python script (`bonsai.py`) that generates an image **locally on macOS Apple Silicon** from a text prompt, using the Bonsai-Image 4B model. It is a wrapper — actual inference happens in upstream MLX / mflux / prism-image-studio code.

- **Input:** a text prompt (English works best — text encoder is Qwen3-4B).
- **Output:** a PNG file on disk. Path is printed to stdout as `✓ Saved: <path>`.
- **Latency:** first call ever ≈ 15 minutes (one-time env + 3.9 GB model download). First call per shape ≈ 2–3 minutes (cold MLX kernel compile). Subsequent calls same shape: seconds to ~1 minute.
- **Side effects:** creates `~/.bonsai-image/` (~6 GB) and `~/Pictures/bonsai/` (output directory).

## When to use this tool

Use `bonsai-cli` when **all** of the following hold:
- User is on macOS with Apple Silicon (M1/M2/M3/M4).
- User wants **local** image generation (privacy, offline, no API cost).
- User does not need photorealistic-frontier quality (Bonsai 4B is small and fast, not Midjourney/Flux Pro replacement).
- Prompt is in English or trivially translatable.

Do **not** use when:
- User is on Intel Mac, Linux, or Windows. (Linux/Windows have GPU paths upstream but `bonsai-cli` doesn't wrap them.)
- User needs an image immediately on first ever call (warn about ~15 min setup).
- User asks for image editing, inpainting, ControlNet, or LoRA — Bonsai 4B is pure text-to-image.

## Canonical invocation

```bash
uv run /path/to/bonsai.py "<prompt>" [options]
```

The user can also invoke via a global symlink (e.g. `bonsai "<prompt>"`) if they set one up — check `which bonsai` before assuming.

### Common option recipes

| User intent | Command |
|---|---|
| Quick image, default size | `uv run bonsai.py "<prompt>"` |
| Landscape 3:2 | `uv run bonsai.py "<prompt>" --size 1248x832` |
| Portrait 2:3 | `uv run bonsai.py "<prompt>" --size 832x1248` |
| Small preview | `uv run bonsai.py "<prompt>" --size 512x512` |
| Reproducible | `uv run bonsai.py "<prompt>" --seed 42` |
| Save to specific path, don't open | `uv run bonsai.py "<prompt>" -o ./out.png --no-open` |
| Smaller / faster (1-bit) | `uv run bonsai.py "<prompt>" --variant binary` |

### Hard constraints

- `--size WxH`: **both W and H must be multiples of 32**. If the user asks for a non-multiple, round to nearest 32 and tell them.
- `--steps`: defaults to 4 (FlowMatchEuler). Changing it rarely helps and slows things down linearly. Don't tune unless the user explicitly asks.
- Prompts longer than a few hundred tokens may be silently truncated by the text encoder. Keep prompts focused.

## Parsing output

A successful run ends with a single line:

```
✓ Saved: /Users/<user>/Pictures/bonsai/<timestamp>_<slug>.png
```

To extract the path reliably from a captured run, prefer one of:

1. **Use `-o`** so you already know the path:
   ```bash
   OUT=$(mktemp -u -t bonsai_XXXX).png
   uv run bonsai.py "<prompt>" -o "$OUT" --no-open
   # OUT now contains the generated image
   ```
2. **Or grep stdout** for the marker line:
   ```python
   line = next(l for l in stdout.splitlines() if l.startswith("✓ Saved:"))
   path = line.split(":", 1)[1].strip()
   ```

Use option 1 in any non-interactive setting (scripts, agents). It's deterministic.

## Detecting and surfacing failures

Exit codes:
- `0` — success, PNG written.
- `1` — script-level error (platform check, missing `uv`, `git`, subprocess failure). Stderr/stdout contains a panel starting with `✗`.
- non-zero from `generate.sh` is bubbled up unchanged.

Common failure modes the agent should pattern-match in output:

| Pattern in output | Meaning | Suggested action |
|---|---|---|
| `This tool requires Apple Silicon` | Wrong platform | Tell user `bonsai-cli` is Apple Silicon Mac only. |
| `uv not found` | uv not installed | Tell user to `brew install uv` or `curl -LsSf https://astral.sh/uv/install.sh \| sh`. |
| `git not found` | CLT missing | Tell user to run `xcode-select --install`. |
| `metal shader compiler isn't available` | Bypass patch didn't apply | Suggest `rm -rf ~/.bonsai-image && uv run bonsai.py …` |
| `Failed to download and build mlx @ git+https://…` | Same root cause as above | Same fix: nuke `~/.bonsai-image/` and retry. |
| `size must be a multiple of 32` | Bad `--size` | Round both dimensions to multiples of 32 and retry. |
| HuggingFace timeout / stall during download | Network issue or HF rate limit | Set `BONSAI_DISABLE_HF_TRANSFER=1`, or behind the GFW set `HF_ENDPOINT=https://hf-mirror.com`. Retry. |
| `uv sync failed, wiping mlx cache and retrying once` | Build cache corruption | Informational — the script auto-retries. If the retry also fails, surface the next traceback. |
| `RuntimeError: ... out of memory` | Not enough unified memory | Try smaller `--size` (e.g. 512x512) or `--variant binary`. |
| `Generation failed (exit N)` | The upstream `generate.sh` returned non-zero | Read the lines above for the actual cause (vLLM stack trace, model file missing, etc.). |

## Environment variables an agent should pass through

If the user has these set, the script and its subprocesses honor them — don't strip them in your subprocess call:

- `HF_ENDPOINT` — HuggingFace mirror (e.g. `https://hf-mirror.com` for China).
- `HF_HUB_ENABLE_HF_TRANSFER` — set to `1` for fast parallel download (default).
- `BONSAI_DISABLE_HF_TRANSFER` — set to `1` to fall back to the `requests` backend.
- `HF_TOKEN` — only needed if the user is rate-limited (the model itself is public).

## Where things live (for follow-up actions)

| Thing | Path |
|---|---|
| The wrapper script | `<repo>/bonsai.py` |
| The cloned upstream demo | `~/.bonsai-image/Bonsai-Image-Demo/` |
| Installed Python env | `~/.bonsai-image/Bonsai-Image-Demo/.venv/` |
| Patched vendored pipeline code | `~/.bonsai-image/Bonsai-Image-Demo/vendor/image-studio/` |
| The model weights | `~/.bonsai-image/Bonsai-Image-Demo/models/bonsai-image-4B-<variant>-mlx/` |
| Default output directory | `~/Pictures/bonsai/` |
| Generation metadata log (JSON) | `~/.bonsai-image/Bonsai-Image-Demo/outputs/<variant>-mlx/generations.json` |

## Integration recipes

### Recipe A — Python (subprocess, capture path)

```python
import subprocess, tempfile, pathlib

def generate(prompt: str, size: str = "1024x1024", seed: int | None = None) -> pathlib.Path:
    out = pathlib.Path(tempfile.mkdtemp()) / "bonsai.png"
    cmd = ["uv", "run", "/path/to/bonsai.py", prompt, "--size", size,
           "-o", str(out), "--no-open"]
    if seed is not None:
        cmd += ["--seed", str(seed)]
    subprocess.run(cmd, check=True)
    return out
```

### Recipe B — LangChain / LangGraph tool

```python
from langchain_core.tools import tool

@tool
def bonsai_generate(prompt: str, size: str = "1024x1024") -> str:
    """Generate an image locally on Apple Silicon. Returns absolute path to PNG.
    
    Args:
        prompt: English text description of the image.
        size: WxH, both dimensions must be multiples of 32. Default 1024x1024.
    """
    import subprocess, tempfile, pathlib
    out = pathlib.Path(tempfile.mkdtemp()) / "bonsai.png"
    subprocess.run(
        ["uv", "run", "/path/to/bonsai.py", prompt,
         "--size", size, "-o", str(out), "--no-open"],
        check=True,
    )
    return str(out)
```

### Recipe C — Claude Code (use the skill)

Drop `skills/bonsai-generate/` from this repo into your project's `.claude/skills/` (or `~/.claude/skills/` for global). Claude Code will auto-discover it; users can then say "generate an image of X" and the skill will be invoked.

### Recipe D — Bash / shell

```bash
out=$(uv run bonsai.py "$1" -o "/tmp/$(date +%s).png" --no-open 2>&1 \
      | awk -F': ' '/^✓ Saved/ {print $2}')
open "$out"
```

## Prompt engineering tips an agent can offer the user

Bonsai 4B is small (4B params, 1.58-bit). It rewards **specific, comma-separated, visual** prompts:

- ✅ `"a tiny bonsai tree, ceramic pot, soft morning light, photorealistic, shallow depth of field"`
- ✅ `"isometric pixel art of a cozy ramen shop at night, neon signs, rainy street"`
- ❌ `"make it really cool"` — too vague.
- ❌ Long paragraphs of narrative — the text encoder truncates.

Avoid:
- Negative prompts (model doesn't use CFG, no negative-prompt support).
- LoRA/style references (not supported).
- Counting many distinct objects (`"exactly 7 cats"` — diffusion is bad at this).

## Versioning & stability

This wrapper depends on upstream `PrismML-Eng/Bonsai-Image-Demo`'s `scripts/generate.sh` interface. If upstream changes its CLI surface or its `vendor/image-studio/pyproject.toml` structure, the patch step in `ensure_vendors()` may stop matching and the install will fall back to source-building MLX. If you see `mlx = { git = ... }` still present after a setup run, that's the signal.

Pin a working revision in your agent's prompt if you need long-term stability:

```bash
# Pin the wrapper itself
curl -L https://raw.githubusercontent.com/vra/bonsai-cli/<sha>/bonsai.py -o bonsai.py
```
