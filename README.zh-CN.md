# bonsai-cli

> Apple Silicon 一行命令文生图,基于 Bonsai-Image 4B(三值 1.58-bit,MLX 推理)。
> 单文件 Python 脚本,通过 `uv` 直接运行,无需手动配置环境。

[English](./README.md) · 中文 · [AGENTS.md](./AGENTS.md) · [skills/](./skills/)

<p align="center">
  <img src="./assets/example.png" width="480" alt="示例输出:陶盘上的小盆景(1024×1024,M 系列上约 165 秒生成)">
</p>

```bash
# 直接从 GitHub 运行 —— 不用 clone,不用下载,不用安装
uv run https://raw.githubusercontent.com/vra/bonsai-cli/main/bonsai.py "一个小猫看电视"
```

或者,如果你已经把仓库 clone 下来了:

```bash
uv run bonsai.py "an icy bonsai tree in a rainy forest with snowy mountains, photorealistic"
```

就这样。首次运行约 15 分钟(装环境 + 下载 3.9 GB 模型),之后每张图几秒到几分钟,看分辨率。

---

## 这个项目解决什么问题

Prism ML 出品的 [Bonsai-Image 4B](https://huggingface.co/prism-ml/bonsai-image-ternary-4B-mlx-2bit) 是一个针对 Apple Silicon 优化的 1.58-bit 文生图扩散模型——transformer 部分仅 1.21 GB,整包约 3.9 GB,4 步采样,完全跑在你本地的 Mac 上。

官方使用方式是克隆 [Bonsai-Image-Demo](https://github.com/PrismML-Eng/Bonsai-Image-Demo) 仓库 → 跑 `setup.sh` → 下模型 → 跑 `generate.sh`。流程上没问题,但在大多数 Mac 上 `setup.sh` 会直接退出——它**强制要求完整 Xcode + Metal Toolchain**,而这个东西其实只有从源码编译 MLX 时才需要,跑 MLX 的预编译 wheel **并不需要**。

`bonsai-cli` 是一个轻量 Python 包装,做的事情:

1. 检查是 Apple Silicon
2. 克隆官方 demo 仓库到 `~/.bonsai-image/`
3. **绕过 Metal Toolchain 强检**,直接用 `uv` 装环境
4. 给 `vendor/image-studio/pyproject.toml` 打补丁,让 MLX 走 PyPI wheel,不再从 git 源编译(从 git 源编译才真的需要 Toolchain)
5. 下载模型权重
6. 调用官方 `scripts/generate.sh` 跑生成
7. PNG 存到 `~/Pictures/bonsai/` 并用预览自动打开

所有重头戏(MLX、mflux、扩散代码)都是上游代码,本仓库只是约 250 行胶水。

## 系统要求

- macOS 13.5+,**Apple Silicon**(M1 / M2 / M3 / M4)。MLX 不支持 Intel Mac。
- Xcode Command Line Tools(`xcode-select --install`),**不需要**完整 Xcode。
- [`uv`](https://docs.astral.sh/uv/) — `brew install uv` 或 `curl -LsSf https://astral.sh/uv/install.sh | sh`
- 磁盘剩余约 5 GB(模型 + venv + 上游仓库)。
- 首次运行需联网(下载 HuggingFace 模型)。

## 安装

不需要"安装"——`bonsai.py` 是一个带 [PEP 723](https://peps.python.org/pep-0723/) 内联依赖的单文件脚本。任选一种:

```bash
# A. 直接从 GitHub 运行(本地除了 ~/.bonsai-image/ 不留任何文件)
uv run https://raw.githubusercontent.com/vra/bonsai-cli/main/bonsai.py "你的 prompt"

# B. 克隆仓库
git clone https://github.com/vra/bonsai-cli.git
cd bonsai-cli

# C. 或者只拿单文件
curl -O https://raw.githubusercontent.com/vra/bonsai-cli/main/bonsai.py
chmod +x bonsai.py
```

可选——做成全局命令:

```bash
mkdir -p ~/.local/bin && ln -sf "$PWD/bonsai.py" ~/.local/bin/bonsai
# 然后任何地方都能用:
bonsai "你的 prompt"
```

## 用法

```bash
# 零安装:直接从 GitHub 跑
uv run https://raw.githubusercontent.com/vra/bonsai-cli/main/bonsai.py "a tiny bonsai on a ceramic plate, soft morning light"

# 最简(本地有 bonsai.py 时)
uv run bonsai.py "a tiny bonsai on a ceramic plate, soft morning light"

# 自定义尺寸(宽高都得是 32 的倍数)
uv run bonsai.py "..." --size 1248x832

# 可复现
uv run bonsai.py "..." --seed 9909

# 切到更小更快的 1-bit 版本
uv run bonsai.py "..." --variant binary

# 指定输出路径,不自动打开
uv run bonsai.py "..." -o ~/Desktop/out.png --no-open

# 完整帮助
uv run bonsai.py --help
```

### 参数说明

| 参数 | 默认值 | 说明 |
|---|---|---|
| `prompt`(位置参数) | — | 用英文效果最好(文本编码器是 Qwen3-4B,中文支持差)。 |
| `--size WxH` | `1024x1024` | 宽高都得是 32 的倍数。 |
| `--seed N` | 随机 | 可复现。 |
| `--steps N` | 4 | FlowMatchEuler 默认 4 步,基本不用改。 |
| `--variant ternary\|binary` | `ternary` | `ternary` = 1.58-bit,质量更好;`binary` = 1-bit,更小更快。 |
| `-o`, `--output PATH` | `~/Pictures/bonsai/<时间戳>_<slug>.png` | 自动建父目录。 |
| `--no-open` | 关 | 不自动用预览打开结果。 |

## 内部目录布局

```
~/.bonsai-image/
└── Bonsai-Image-Demo/        ← git clone --depth 1 PrismML-Eng/Bonsai-Image-Demo
    ├── .venv/                ← uv venv --python 3.11
    ├── vendor/
    │   ├── image-studio/     ← clone PrismML-Eng/image-studio(打过补丁)
    │   └── mflux-prism/      ← clone PrismML-Eng/mflux-prism
    ├── models/
    │   └── bonsai-image-4B-ternary-mlx/   ← 从 HuggingFace 下来的 ~3.9 GB
    └── scripts/generate.sh   ← 最终调用的脚本
```

打到 `vendor/image-studio/pyproject.toml` 上的补丁:

```toml
# 改之前:
[tool.uv.sources]
mflux = { git = "https://github.com/PrismML-Eng/mflux-prism.git", rev = "…" }
mlx   = { git = "https://github.com/PrismML-Eng/mlx.git",          rev = "…" }

# 改之后:
[tool.uv.sources]
mflux = { path = "../mflux-prism", editable = true }
# (mlx 这行被删 —— uv 回退到 PyPI 上预编译好 Metal shader 的 wheel,
#  这样就完全不需要 Xcode/Metal Toolchain)
```

这一个小改动是整个流水线能在裸 CLT 的 Mac 上跑起来的关键。

## 性能参考

作者机器上的一次实测:

| 阶段 | 耗时 |
|---|---|
| 首次环境安装(只跑一次) | ~1 分钟 |
| 模型下载 ~3.9 GB(只跑一次) | ~13 分钟 |
| 第一张图,1024×1024(冷启动 + MLX 内核编译) | ~165 秒 |
| 同尺寸的后续图 | 快得多(内核缓存命中) |

如果要批量生成,上游的 `serve.sh` 会让权重常驻显存,速度显著更快。本脚本是给「偶尔一张」场景用的。

```bash
# 起常驻服务(带 web UI,端口 :3000)
~/.bonsai-image/Bonsai-Image-Demo/scripts/serve.sh
```

## 常见问题

**报 `metal shader compiler isn't available`**
理论上我们已经绕过这个检查。如果还报错,说明 `~/.bonsai-image/Bonsai-Image-Demo/vendor/image-studio/pyproject.toml` 没打上补丁。删掉 `~/.bonsai-image/` 重跑即可。

**`uv sync` 报 setuptools / cmake 解析失败**
说明 MLX 在从源码编译而不是用 wheel。检查 `vendor/image-studio/pyproject.toml` 里是不是还有 `mlx = { git = ... }` 这一行。如果有,说明补丁步骤跳过了——删掉 `~/.bonsai-image/Bonsai-Image-Demo/vendor/image-studio/` 重跑。

**HuggingFace 下载慢或卡住**
默认开启了 `hf-transfer`,通常能跑满带宽。如果卡了,`export BONSAI_DISABLE_HF_TRANSFER=1` 后重跑,会回落到 `requests` 后端(慢但稳)。

**国内网络访问 HuggingFace 慢**
可以提前在 shell 里设 `export HF_ENDPOINT=https://hf-mirror.com` 走镜像。

**报 `size must be a multiple of 32`**
宽高都要是 32 的倍数。例如 `1024x1024`、`1248x832`、`512x768` 等。

**想彻底重置**
```bash
rm -rf ~/.bonsai-image
```

**磁盘不够**
模型 ~3.9 GB,`.venv` ~2 GB,先确认至少有 6 GB 空闲再跑。

## 给 AI Agent 用的接入文档

本仓库提供了一等公民级的 AI agent 接入说明,方便 Claude Code / Cursor / Aider / LangChain / 自研 agent 把 `bonsai-cli` 当工具调用:

- **[`AGENTS.md`](./AGENTS.md)** —— 按 [agents.md 约定](https://agents.md/) 写的指南:何时调用、标准 CLI 接口、输出解析、报错模式表、环境变量,以及 4 个现成集成示例(Python subprocess、LangChain `@tool`、Claude Code skill、Bash)。
- **[`skills/bonsai-generate/`](./skills/bonsai-generate/)** —— 一个完整的 [Claude Code skill](https://docs.claude.com/en/docs/claude-code/skills),包含 preflight 检查、prompt 改写决策树、尺寸查表、延迟预期、报错→修复对照表。

接入 Claude Code 二选一:

```bash
# 项目级(随仓库分享给协作者):
ln -s "$PWD/skills/bonsai-generate" .claude/skills/bonsai-generate

# 或用户级:
cp -r skills/bonsai-generate ~/.claude/skills/
```

放好之后 Claude Code 会自动发现 —— 用户说「给我生成一张小盆景的图」就会自动触发这个 skill。

其他 agent 框架(LangChain、AutoGen、Cursor、Aider 等),参考 [`AGENTS.md` 的集成示例段](./AGENTS.md#integration-recipes)。

## 仓库结构

```
bonsai-cli/
├── bonsai.py                       # 整个工具(PEP 723 内联依赖)
├── README.md                       # English
├── README.zh-CN.md                 # 中文(本文件)
├── AGENTS.md                       # 给 AI 编码 agent 的接入说明
├── skills/
│   └── bonsai-generate/
│       └── SKILL.md                # Claude Code skill(扔到 .claude/skills/ 即可)
├── assets/
│   └── example.png                 # README 顶部那张示例图
├── LICENSE                         # Apache 2.0(与上游一致)
└── .gitignore
```

## 致谢

本工具只是一个包装。模型本身和推理流水线归功于以下上游项目:

- **[prism-ml/bonsai-image-ternary-4B-mlx-2bit](https://huggingface.co/prism-ml/bonsai-image-ternary-4B-mlx-2bit)** —— 模型本身
- **[PrismML-Eng/Bonsai-Image-Demo](https://github.com/PrismML-Eng/Bonsai-Image-Demo)** —— 官方 demo 和安装脚本
- **[PrismML-Eng/image-studio](https://github.com/PrismML-Eng/image-studio)** —— `FluxPipeline` 推理代码
- **[filipstrand/mflux](https://github.com/filipstrand/mflux)** —— mflux-prism fork 的源头
- **[ml-explore/mlx](https://github.com/ml-explore/mlx)** —— Apple 出品的 Apple Silicon 数组框架

如果本工具对你有帮助,请先去上游仓库点 Star。

## 协议

Apache 2.0,与上游 Bonsai-Image-Demo 保持一致。见 [LICENSE](./LICENSE)。

本仓库为社区维护,**与 Prism ML 和 Apple 无任何官方关系**。
