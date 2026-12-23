<div align="center">

<img src="docs/icon.png" width="112" alt="GameDevKit icon: a white toolbox on green">

# GameDevKit

**Set up a game project so that AI agents can work on it and you keep the decisions.**

It adds agent roles, rules, a plan-to-QA workflow and document templates to an Unreal, Unity or Godot project you already have.

**English** · [한국어](README.ko.md)

[Install](#install) · [With the two hubs](#gamedevhub-and-gameassethub) · [Engines and AI tools](#engines-and-ai-tools) · [Safeguards](#safeguards) · [Folders](#folders) · [Changes](CHANGELOG.md)

[![AGPL-3.0 License](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/downloads/)

</div>

## Install

You need **Python 3.11 or later**, **Git**, and a game project already created in your engine.

### Ask your AI agent

Paste this in the game project's folder:

```text
Clone https://github.com/SoftHamzzi/GameDevKit.git outside this project, read its BOOTSTRAP.md, and set up this game project with GameDevKit (workflow, GameAssetHub MCP, and the GameDevHub dashboard). Ask me only for choices you cannot detect.
```

### Or run it yourself

```sh
git clone https://github.com/SoftHamzzi/GameDevKit.git
cd GameDevKit
python setup.py --project "/path/to/game" --harness omp
```

On Windows, `bootstrap.ps1` finds Python for you and takes the same options:

```powershell
.\bootstrap.ps1 --project "C:/Projects/ExampleGame" --engine unreal --harness claude-code
```

`--harness` is the AI tool you use: `omp`, `claude-code`, `codex` or `mixdog`. The engine is detected when you leave out `--engine`. `python setup.py` without options asks its questions one by one.

| Option | What it does |
| --- | --- |
| `--verify` | With the same options as before, compares the files and writes nothing |
| `--offline` | Writes the configuration without using the network |
| `--asset-hub-dir`, `--dashboard-dir` | Uses a GameAssetHub or GameDevHub folder you already have |
| `--no-install-asset-hub`, `--no-install-dashboard` | Leaves that tool out |
| `--values` | Reads your own names and paths from a JSON file, see [PLACEHOLDERS.md](PLACEHOLDERS.md) |

Setup stops before writing if a file it would create already exists with other contents. At the end it prints the command that opens the dashboard. [BOOTSTRAP.md](BOOTSTRAP.md) has every step, and [installation references](docs/install/README.md) cover the engines, Blender and audio. Starting a new Unreal project? Use the [day-one checklist](docs/ue-day1-checklist.md).

## GameDevHub and GameAssetHub

The kit writes files into your project. The two hubs are separate programs you look at while you work. Each also runs without the kit.

| | What it is for | What the kit does with it |
| --- | --- | --- |
| [GameDevHub](https://github.com/SoftHamzzi/GameDevHub) | A dashboard of your project: open questions, failed checks, plans, agent roles | Fetches the latest release and writes `gamedevhub.json`, so it finds your folders |
| [GameAssetHub](https://github.com/SoftHamzzi/GameAssetHub) | A browser and review studio for models, images and sounds | Fetches the latest release and connects it to your AI tool through MCP |

Both are placed in `.hub/vendor/`, which Git ignores. Running setup again moves them to a newer release.

This installer used to be part of the GameDevHub repository. If you set up a project with it then, see [what to remove by hand](BOOTSTRAP.md#1-choose-what-to-install).

## Engines and AI tools

| Engines | AI tools |
| --- | --- |
| [Unreal Engine](engines/unreal/adapter.md) · C++ and editor Python | [omp](harness/omp/README.md) · [Claude Code](harness/claude-code/README.md) |
| [Unity](engines/unity/adapter.md) · C# | [Codex](harness/codex/README.md) · [Mixdog](harness/mixdog/README.md) |
| [Godot](engines/godot/adapter.md) · GDScript and C# guidance | All four work with all three engines |

omp and Claude Code get the MCP registration in the project. Codex and Mixdog get a separate snippet for the main agent only, because their settings cannot keep an MCP server away from subagents. See [permission details](BOOTSTRAP.md#4-connect-live-tools).

The agent files are in English. Most of the guides in `core/`, `engines/` and `docs/install/` are in Korean.

## Safeguards

- **You decide.** Design approval, starting and closing the editor, and release stay with you and the main agent. Plans separate what QA can check from what a person must look at.
- **Limited permissions.** Each role lists its own tools and servers where the AI tool can enforce that. Do not delegate from a session whose MCP access passes on to subagents.
- **Early checks.** Scripts look for growing includes, new `friend` declarations, unregistered runtime asset paths and numbered Content folders. Use `-AgentMode` only in an isolated copy of an Unreal generator.
- **Local.** The dashboard and the asset hub run on your computer. Setup does not start an editor, change global settings of your AI tool, stage files or commit. Look through the generated files before you share them, above all the ones with paths of your computer.

## Folders

| Path | What is inside |
| --- | --- |
| [`core/`](core/) | Workflows, skills, rules, roles, art/audio guidance, destructive-command guard |
| [`engines/`](engines/) | Engine adapters, code constraints, and tooling |
| [`harness/`](harness/) | Four installers and harness-specific configuration |
| [`templates/project/`](templates/project/) | Project rules, status, design, plan, and art templates |
| [`tools/`](tools/) | Renderer, architecture and hygiene checks, and tests |
| [`docs/`](docs/) | Installation guidance and workflow safeguards |
| [`examples/`](examples/) | Editable values and a small fictional project example |

[Verification](docs/verification.md) lists the kit's own tests.

## License

[GNU AGPL v3.0](LICENSE) · © 2026 SoftHamzzi
