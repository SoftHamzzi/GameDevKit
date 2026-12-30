<div align="center">

<img src="docs/icon.png" width="112" alt="GameDevKit icon: a white toolbox on green">

# GameDevKit

**The files that let AI agents work on your game while you keep the decisions.**

It adds agent roles, rules, a plan-to-QA workflow and document templates to an Unreal, Unity or Godot project you already have.

**English** · [한국어](README.ko.md)

[Install](#install) · [With the two hubs](#gamedevhub-and-gameassethub) · [Engines and AI tools](#engines-and-ai-tools) · [Safeguards](#safeguards) · [Folders](#folders) · [Changes](CHANGELOG.md)

[![AGPL-3.0 License](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/downloads/)

</div>

## Install

This repository is the pack of files. The place to install and update them is **GameDevHub**.

1. Get [GameDevHub](https://github.com/SoftHamzzi/GameDevHub) and open your project in it.
2. Open the **Setup** page. It finds your engine and AI tool, and shows what it would write before it writes.
3. Come back to the same page later. When this kit has a new version, one button updates the project.

Files you changed yourself stay as you wrote them. When you and the kit both changed a file, you choose. The last change can be taken back.

You need **Python 3.11 or later**, **Git**, and a game project already created in your engine.

### Or on the command line

The same steps, without the page:

```sh
git clone https://github.com/SoftHamzzi/GameDevKit.git
cd GameDevKit
python setup.py --project "/path/to/game"
```

To update later, run `git pull` here and then the same command again. `python setup.py` without options asks for the folder. On Windows, `bootstrap.ps1` finds Python for you and takes the same options.

| Option | What it does |
| --- | --- |
| `--plan` | Shows what would change and writes nothing |
| `--take PATH` | Uses the kit's version of a file you both changed |
| `--undo` | Takes the last change back |
| `--on`, `--off` | Adds or leaves out parts: `art`, `audio`, `lfs`, `asset-hub`, `dashboard`, `multi-account` |
| `--harness` | Your AI tool: `omp`, `claude-code`, `codex` or `mixdog`. Found by itself when left out |
| `--values` | Reads your own names and paths from a JSON file, see [PLACEHOLDERS.md](PLACEHOLDERS.md) |
| `--own-values` | Uses the names, paths and commands that came with the project in `.hub/values.json`. Setup lists them first |
| `--asset-hub-dir` | Uses a GameAssetHub folder you already have, in GameDevHub only. Your AI tool is connected only to the copy in your own folder; name that one, `~/.gamedevhub/tools/GameAssetHub`, to go back to it. One that only the project's files name is not used by itself |
| `--update-tools` | Updates only GameAssetHub and GameDevHub in your own folder |
| `--state DIR` | Your own folder for the two hubs, what setup wrote and the copies for `--undo`. `~/.gamedevhub` when left out |
| `--fetch never` | Does not use the network |

An AI agent can run it for you: ask it to follow [BOOTSTRAP.md](BOOTSTRAP.md), which has every step. [Installation references](docs/install/README.md) cover the engines, Blender and audio. Starting a new Unreal project? Use the [day-one checklist](docs/ue-day1-checklist.md).

## GameDevHub and GameAssetHub

The kit is files for your project. The two hubs are programs you look at while you work. Each also runs without the kit.

| | What it is for | What it has to do with the kit |
| --- | --- | --- |
| [GameDevHub](https://github.com/SoftHamzzi/GameDevHub) | The place to see your project: open questions, checks, plans, agent roles | Installs and updates the kit on its Setup page. The kit writes `gamedevhub.json`, so it finds your folders |
| [GameAssetHub](https://github.com/SoftHamzzi/GameAssetHub) | A browser and review studio for models, images and sounds | The kit downloads it to your own folder, outside the project, and connects it to your AI tool through MCP. With omp, it also adds the hub's add-on, so your answers reach the running session without touching what you are typing (GameAssetHub 1.7) |

**ArtHarness** is a separate, optional skill for art direction, and a trial: [ArtHarness](https://github.com/SoftHamzzi/ArtHarness). The kit does not install it. Install it from the ArtHarness tile on GameDevHub's Setup page; without the hub, follow the ArtHarness README. With it installed, its six stops lead the art work and the kit's art pages are the making detail. Without it, nothing changes.

The kit used to be part of the GameDevHub repository. If you set up a project with it then, see [what to remove by hand](BOOTSTRAP.md#1-choose-what-to-install).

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
