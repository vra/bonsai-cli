---
name: bonsai-generate
description: Generate an image locally on macOS Apple Silicon from a text prompt using the Bonsai-Image 4B model via bonsai-cli. Use this skill when the user asks to create, generate, draw, render, or visualize an image and they are on a Mac with M1/M2/M3/M4 silicon. Do NOT use for cloud APIs (DALL-E, Midjourney, Flux Pro), image editing/inpainting, or non-Mac platforms.
---

# bonsai-generate

Local Apple Silicon text-to-image via `bonsai-cli`. Wraps the Bonsai-Image 4B model (1.58-bit ternary, MLX, ~3.9 GB).

## When to use this skill

Match **all** of:
- User is on macOS with Apple Silicon (`uname -sm` returns `Darwin arm64`).
- User wants a generated image (text-to-image).
- User wants it local (privacy, offline, no API key, free).

Skip when:
- User asks to edit / inpaint / outpaint an existing image (Bonsai is pure t2i).
- User wants frontier quality (Midjourney v6 / Flux Pro / Imagen 3 level) — Bonsai 4B is small and fast, not best-in-class.
- User is on Linux, Windows, or Intel Mac.
- User wants multiple variants with a single API call — call this skill N times instead.

## Preflight

Before the first ever invocation, confirm the environment:

```bash
test "$(uname -sm)" = "Darwin arm64" || echo "NOT APPLE SILICON"
command -v uv  >/dev/null || echo "NEED: brew install uv"
command -v git >/dev/null || echo "NEED: xcode-select --install"
```

If any line prints, surface it to the user and stop. Do not attempt the run.

Also locate the script:

```bash
which bonsai 2>/dev/null \
  || ls ~/bonsai-cli/bonsai.py 2>/dev/null \
  || echo "Need to clone: git clone https://github.com/vra/bonsai-cli ~/bonsai-cli"
```

## Standard invocation

Always pass `-o` (explicit output path) and `--no-open` (don't pop Preview) in agentic contexts. This makes the output path deterministic and avoids stealing focus.

```bash
OUT="$(mktemp -t bonsai_XXXX).png"
uv run /path/to/bonsai.py "<PROMPT>" \
    --size 1024x1024 \
    -o "$OUT" \
    --no-open
# On exit 0, image is at $OUT.
```

### Decision tree for `--size`

| User cue | Use |
|---|---|
| "square", default | `1024x1024` |
| "landscape", "wallpaper", "16:9-ish" | `1248x832` (3:2) or `1280x768` (5:3) |
| "portrait", "phone", "story" | `832x1248` (2:3) or `768x1280` (3:5) |
| "thumbnail", "small", "quick" | `512x512` |
| User specifies WxH | Round both to nearest multiple of 32, tell them. |

### Other flags

- `--seed N` — pass when the user says "same as before", "reproducible", or you want to vary one axis at a time.
- `--variant binary` — use only if user explicitly asks for "faster" or "smaller" and accepts lower quality. Default `ternary` is right for almost everyone.
- `--steps N` — **don't touch**. Default 4 is the model's design point.

## Prompt engineering (give this to the user too)

Bonsai 4B responds best to:
- **Comma-separated visual descriptors**: subject, setting, lighting, style, framing.
- **Concrete nouns and adjectives**, not narrative.
- **One main subject**. It struggles with multi-subject composition and exact counts.

Quick rewrites:

| User said | Better prompt to pass |
|---|---|
| "cool city at night" | `"cyberpunk city street at night, neon signs, wet pavement reflections, low angle, cinematic, photorealistic"` |
| "my dog" | (ask for breed/colors/setting first) `"a golden retriever puppy sitting on grass, soft afternoon sunlight, shallow depth of field, photorealistic"` |
| "logo for my coffee shop" | `"minimalist logo of a coffee bean and steam, flat design, single brown tone on cream background, vector style"` |

Don't bother with: negative prompts, LoRA refs, "ultra-HD 8K masterpiece" filler (the encoder ignores it).

## Latency expectations to set with the user

- **First-ever call**: ~15 minutes (env install ~1 min + 3.9 GB model download ~13 min). Warn explicitly: "First run downloads ~3.9 GB and takes ~15 minutes — only happens once."
- **First call at a new size**: ~2–3 minutes (MLX kernel compile).
- **Subsequent calls same size**: 10 s – 90 s depending on resolution.

If the user is running multiple prompts in a row, suggest the upstream warm server:

```bash
~/.bonsai-image/Bonsai-Image-Demo/scripts/serve.sh
```

Then use `scripts/send_request.sh` (or HTTP POST to `:8000/generate`) instead — weights stay loaded.

## Failure handling

| Symptom in stdout/stderr | Cause | Fix |
|---|---|---|
| `This tool requires Apple Silicon` | Not Mac arm64 | Tell user, stop. |
| `uv not found` | uv not installed | `brew install uv` |
| `git not found` | CLT missing | `xcode-select --install` |
| `metal shader compiler isn't available` | The mlx-git-source patch didn't apply (rare) | `rm -rf ~/.bonsai-image && retry` |
| `Failed to download and build mlx @ git+https://…` | Same root cause | Same fix |
| `size must be a multiple of 32` | Bad `--size` | Round both dims to ×32, retry |
| HF download hangs | Network / mirror needed | `export HF_ENDPOINT=https://hf-mirror.com` (in China) and/or `BONSAI_DISABLE_HF_TRANSFER=1` |
| `RuntimeError: ... out of memory` | Resolution too large | Try `512x512`, or `--variant binary` |
| `Generation failed (exit N)` | Upstream `generate.sh` failed | Read lines above for the actual cause |

## After-action

Always:
1. Show the absolute path to the generated PNG.
2. If you can render images in your UI, embed it.
3. Offer one of: "regenerate with different seed", "try different size", "refine the prompt".

Do not:
- Re-run automatically on failure without asking.
- Delete `~/.bonsai-image/` without confirming with the user.
- Generate batches of >5 images without confirmation — each costs real GPU time on the user's machine.

## One-line cheat

For a quick mental model:

```
uv run bonsai.py "<english prompt>" --size <WxH-mult-of-32> -o <path> --no-open
```

That's the whole API surface you need.
