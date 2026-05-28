#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["rich>=13"]
# ///
"""
bonsai — Apple Silicon one-line text-to-image, powered by Bonsai-Image 4B.

A thin wrapper around the official PrismML-Eng/Bonsai-Image-Demo that
auto-installs the environment and runs the official generate.sh end-to-end,
without requiring the full Xcode app or Metal Toolchain (CLT is enough).

Usage:
    # Zero-install: run directly from GitHub (no clone required)
    uv run https://raw.githubusercontent.com/vra/bonsai-cli/main/bonsai.py "a tiny bonsai tree on a ceramic plate"

    # Or, with the file local:
    uv run bonsai.py "a tiny bonsai tree on a ceramic plate, soft morning light"
    uv run bonsai.py "..." --size 1248x832 --seed 9909
    uv run bonsai.py "..." --variant binary           # smaller 1-bit variant
    uv run bonsai.py "..." -o ~/Desktop/out.png --no-open

First run takes ~15 minutes (env setup ~1 min + 3.9 GB model download ~13 min).
Subsequent runs only re-execute the generate step.

Project:   https://github.com/vra/bonsai-cli
License:   Apache-2.0 (matches upstream Bonsai-Image-Demo)
Upstream:  https://github.com/PrismML-Eng/Bonsai-Image-Demo
Model:     https://huggingface.co/prism-ml/bonsai-image-ternary-4B-mlx-2bit
"""
from __future__ import annotations

import argparse
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from rich.console import Console
from rich.panel import Panel

REPO_URL = "https://github.com/PrismML-Eng/Bonsai-Image-Demo.git"
WORK_DIR = Path.home() / ".bonsai-image"
DEMO_DIR = WORK_DIR / "Bonsai-Image-Demo"
OUT_DIR = Path.home() / "Pictures" / "bonsai"

# Supply-chain defense (same idea as upstream setup.sh): only install packages
# published N+ days ago. Set to 0 to disable. Disabled by default because it
# often blocks fresh build deps like setuptools.
PACKAGE_MIN_AGE_DAYS = 0

VENDOR_REPOS = [
    ("image-studio", "https://github.com/PrismML-Eng/image-studio.git"),
    ("mflux-prism",  "https://github.com/PrismML-Eng/mflux-prism.git"),
]

console = Console()


def die(msg: str) -> None:
    console.print(f"[bold red]✗ {msg}[/]")
    sys.exit(1)


def check_platform() -> None:
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        die("This tool requires Apple Silicon (M1/M2/M3/M4) macOS.")
    if shutil.which("git") is None:
        die("git not found. Install Xcode Command Line Tools: xcode-select --install")


def sh(cmd: list[str | Path], cwd: Path | None = None) -> None:
    console.print(f"[dim]$ {' '.join(str(x) for x in cmd)}[/]")
    subprocess.run([str(x) for x in cmd], cwd=cwd, check=True)


def ensure_repo() -> None:
    if DEMO_DIR.exists():
        return
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    console.print(Panel(f"Cloning Bonsai demo into {DEMO_DIR}", style="cyan"))
    sh(["git", "clone", "--depth", "1", REPO_URL, DEMO_DIR])


def ensure_uv() -> str:
    uv = shutil.which("uv")
    if uv is None:
        die("uv not found. Install with `brew install uv` or see https://docs.astral.sh/uv/")
    return uv


def ensure_vendors() -> None:
    """Clone prism-image-studio + mflux-prism into vendor/, then rewrite
    image-studio's mflux dep from a git ref to a local path so uv doesn't
    treat the same source as two different URLs and install it twice."""
    vendor = DEMO_DIR / "vendor"
    vendor.mkdir(exist_ok=True)
    for name, url in VENDOR_REPOS:
        target = vendor / name
        if (target / ".git").exists():
            continue
        console.print(f"[dim]→ clone {name}[/]")
        sh(["git", "clone", "--depth", "1", url, target])

    studio_pp = vendor / "image-studio" / "pyproject.toml"
    if studio_pp.exists():
        text = studio_pp.read_text()
        new_text = text
        # mflux: git ref → local path (so uv doesn't dedupe-fail on URL mismatch)
        new_text = re.sub(
            r"^mflux = \{ git = .*$",
            'mflux = { path = "../mflux-prism", editable = true }',
            new_text,
            flags=re.MULTILINE,
        )
        # mlx: strip the git-fork source so uv falls back to the prebuilt PyPI
        # wheel. Otherwise uv would build mlx from PrismML-Eng/mlx source,
        # which requires full Xcode + Metal Toolchain.
        new_text = re.sub(
            r"^mlx = \{ git = .*$\n?",
            "",
            new_text,
            flags=re.MULTILINE,
        )
        if new_text != text:
            studio_pp.write_text(new_text)
            console.print("[dim]→ patched vendor/image-studio/pyproject.toml[/]")


def uv_sync(uv: str) -> None:
    """Run `uv sync`. On failure, wipe cached mlx artifacts and retry once
    (same recovery logic as upstream setup.sh)."""
    base_cmd = [uv, "sync"]
    if PACKAGE_MIN_AGE_DAYS > 0:
        cutoff = (
            datetime.now() - timedelta(days=PACKAGE_MIN_AGE_DAYS)
        ).strftime("%Y-%m-%d")
        base_cmd += ["--exclude-newer", cutoff]

    try:
        sh(base_cmd, cwd=DEMO_DIR)
        return
    except subprocess.CalledProcessError:
        console.print("[yellow]⚠ uv sync failed, wiping mlx cache and retrying once[/]")

    cache = Path.home() / ".cache" / "uv"
    for sub in ("git-v0/checkouts", "builds-v0", "sdists-v0"):
        base = cache / sub
        if not base.exists():
            continue
        for p in base.glob("*mlx*"):
            shutil.rmtree(p, ignore_errors=True)

    sh(base_cmd + ["--reinstall-package", "mlx"], cwd=DEMO_DIR)


def ensure_setup() -> None:
    """Bypass setup.sh's strict Metal Toolchain check and run the rest of
    its install steps directly.

    The PyPI wheel of mlx ships preprocessed Metal shaders inside it and
    only uses macOS's built-in Metal framework at runtime, so `xcrun metal`
    (the shader compiler) is not actually needed. Upstream's check is meant
    for contributors building mlx from source — false-positive for end users.
    """
    venv_py = DEMO_DIR / ".venv" / "bin" / "python"
    # Use "mflux is importable from the venv" as the install-complete signal —
    # more reliable than just checking for the .venv directory's existence.
    mflux_installed = any(
        (DEMO_DIR / ".venv" / "lib").glob("python*/site-packages/mflux")
    )
    if venv_py.exists() and mflux_installed:
        return

    console.print(
        Panel(
            "First-run setup (bypassing the Metal Toolchain check, using the mlx PyPI wheel)",
            style="cyan",
        )
    )
    uv = ensure_uv()

    if not venv_py.exists():
        sh([uv, "venv", DEMO_DIR / ".venv", "--python", "3.11"], cwd=DEMO_DIR)

    ensure_vendors()
    uv_sync(uv)

    # Mark scripts/*.sh executable (upstream setup.sh does this at the end;
    # we skipped it so we do it here).
    for s in (DEMO_DIR / "scripts").glob("*.sh"):
        s.chmod(s.stat().st_mode | 0o111)


def ensure_model(variant: str) -> None:
    # download_model.sh lands files in models/bonsai-image-4B-<variant>-mlx/
    model_dir = DEMO_DIR / "models" / f"bonsai-image-4B-{variant}-mlx"
    if model_dir.exists() and any(model_dir.iterdir()):
        return
    bits = "2-bit" if variant == "ternary" else "1-bit"
    console.print(
        Panel(f"Downloading the {variant} ({bits}) model, ~3.9 GB", style="cyan")
    )
    sh(["sh", "./scripts/download_model.sh", variant], cwd=DEMO_DIR)


def slugify(text: str, n: int = 40) -> str:
    s = re.sub(r"[^\w\s-]", "", text.lower())
    s = re.sub(r"[\s_-]+", "_", s).strip("_")
    return s[:n] or "image"


def generate(
    prompt: str,
    size: str,
    seed: int | None,
    steps: int | None,
    output: Path,
    open_img: bool,
) -> None:
    args: list[str | Path] = [
        "sh", "./scripts/generate.sh",
        "-p", prompt,
        "--size", size,
        "--output", output,
    ]
    if seed is not None:
        args += ["--seed", str(seed)]
    if steps is not None:
        args += ["--steps", str(steps)]
    if open_img:
        args += ["--open"]
    sh(args, cwd=DEMO_DIR)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="bonsai",
        description="Apple Silicon one-line text-to-image (Bonsai-Image 4B)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("prompt", help="Text prompt (wrap in quotes). English works best.")
    p.add_argument(
        "--size", default="1024x1024",
        help="Image size as WxH. Both must be multiples of 32. (default: 1024x1024)",
    )
    p.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")
    p.add_argument(
        "--steps", type=int, default=None,
        help="Sampling steps (FlowMatchEuler default is 4; rarely worth changing)",
    )
    p.add_argument(
        "--variant", choices=["ternary", "binary"], default="ternary",
        help="ternary = 1.58-bit (better quality, default); binary = 1-bit (smaller, faster)",
    )
    p.add_argument(
        "-o", "--output", type=Path, default=None,
        help=f"Output path (default: {OUT_DIR}/<timestamp>_<slug>.png)",
    )
    p.add_argument(
        "--no-open", action="store_true",
        help="Don't auto-open the result in Preview",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()
    check_platform()
    ensure_repo()
    ensure_setup()
    ensure_model(args.variant)

    if args.output is None:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        args.output = OUT_DIR / f"{ts}_{slugify(args.prompt)}.png"
    else:
        args.output = args.output.expanduser().resolve()
        args.output.parent.mkdir(parents=True, exist_ok=True)

    console.print(
        Panel.fit(
            f"[bold]prompt[/]   {args.prompt}\n"
            f"[bold]size[/]     {args.size}\n"
            f"[bold]variant[/]  {args.variant}\n"
            f"[bold]output[/]   {args.output}",
            title="Bonsai generate",
            border_style="green",
        )
    )

    try:
        generate(
            args.prompt, args.size, args.seed, args.steps,
            args.output, not args.no_open,
        )
    except subprocess.CalledProcessError as e:
        die(f"Generation failed (exit {e.returncode}). See logs above for the cause.")

    console.print(f"\n[bold green]✓ Saved:[/] [bold]{args.output}[/]")


if __name__ == "__main__":
    main()
