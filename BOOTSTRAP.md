# Bootstrap a game project

A person installs and updates the kit on the **Setup** page of [GameDevHub](https://github.com/SoftHamzzi/GameDevHub). This page is for the command line and for AI agents: use `setup.py` directly, or `bootstrap.ps1` on Windows. **All of them run the same steps**. No game project, application login, global harness settings, editor launch, or Git commit is created by setup.

## 0. Prerequisites

- GameDevKit checkout (for example, `C:/Tools/GameDevKit`) and a separate game project directory.
- Python 3.11+, Git on `PATH`, the chosen engine/harness, and optionally Blender. Set `BLENDER_EXE` when Blender is not discoverable.
- Create the project using the engine before running setup. The CLI detects `.uproject`, `ProjectSettings/ProjectVersion.txt`, or `project.godot` at the target root or one folder below. For multiple projects, name one with `--engine-project`.

## 1. Choose what to install

`unreal`, `unity`, `godot` × `omp`, `claude-code`, `codex`, `mixdog` are supported. Omit `--engine` and `--harness` to detect them. Setup looks for an AI tool this project already has files for, then for its folder in the project, then for its program on this computer.

Add parts with `--on` and leave them out with `--off`, separated by commas:

| Part | What it adds | At first |
| --- | --- | --- |
| `art` | The modeler role, Blender scripts and art documents | on |
| `audio` | The sound guide and licence notes | off |
| `lfs` | Models, pictures and sounds kept in Git LFS | off |
| `asset-hub` | GameAssetHub, connected to the AI tool | on |
| `dashboard` | `gamedevhub.json`, so GameDevHub finds the folders | on |
| `multi-account` | omp moves to a second Claude account; needs the account values in [PLACEHOLDERS.md](PLACEHOLDERS.md) | off |

The choice is remembered for the next update. Leaving a part out removes its files that you did not change.

Neither tool is copied into the project. Setup fetches the latest released version into `tools/` in your own folder (`~/.gamedevhub`), one copy for all your projects, and running it again, or with `--update-tools` for these two alone, moves to a newer release. A release is checked before it takes the old one's place. If a tool is already on this computer, name its folder with `--asset-hub-dir` or `--dashboard-dir`: that folder is used as it is and never updated by setup. An asset hub named this way is shown by GameDevHub but not connected to the AI tool, which would run a changed program without asking; `--asset-hub-dir ~/.gamedevhub/tools/GameAssetHub` goes back to the copy in your own folder. A `game-asset-hub` entry in `.omp/mcp.json`, `.mcp.json` or `.codex/config.toml` that already starts another copy is left alone, and setup names it. An asset hub that only `gamedevhub.json` names is not used until you name it yourself, and one that changed since has to be named again. Its folder must hold no links. GameDevKit 1.0.0 put both tools into `.hub/vendor/` in the project; that folder is not used any more, and you can delete it.

**Projects set up before the split:** the old kit put a `ProjectMap` folder in `TOOLS_DIR` and files named `GameDevHub` in the agent folders (`.codex/rules/GameDevHub.rules`, `~/.GameDevHub`). It also wrote `GameAssetHub/hub_config.json` in `TOOLS_DIR`, which GameAssetHub could not open; the file now sits in the project root. If your MCP file still names the old one, setup lists it as changed by both: use `--take` with that file. Setup does not delete old files. After checking the new files, remove those by hand.

## 2. Set project values

Use engine defaults for a first pass or supply `--values project-values.json`. See [PLACEHOLDERS.md](PLACEHOLDERS.md). Set the game title, language, actual executable paths and document planning assumptions; let the game owner confirm design, balance, and performance targets.

Values that came with the project, in a `.hub/values.json` setup did not write on this computer, are not used at once: setup lists them and stops. Read them, because they become commands and paths your AI tool runs, then run setup again with `--own-values`.

```json
{
  "GAME_TITLE": "Observatory",
  "TOOLS_DIR": "Tools",
  "DOC_LANGUAGE": "English"
}
```

## 3. Install, update, undo

```sh
python setup.py --project "/path/to/game" --engine unreal --harness omp --values project-values.json
```

```powershell
.\bootstrap.ps1 --project 'C:/Projects/Observatory' --engine unreal --harness omp --values project-values.json
```

`python setup.py` without arguments asks for the folder. Add `--plan` to see the result without writing. Run the same command again to update: options and values are remembered, so `--project` is enough.

Setup keeps a record of what it wrote in your own folder, `~/.gamedevhub` (or `GAMEDEVHUB_HOME`, or `--state DIR`), never in the project, and sorts every file by it:

| What setup says | What it means | What happens |
| --- | --- | --- |
| New, Updated | You did not touch it | Written |
| No longer needed | The kit dropped it and you did not touch it | Removed |
| Yours | You changed it, the kit did not | Left alone |
| Changed by you and by the kit | Both changed | Yours stays. `--take PATH` uses the kit's |

In `.gitignore`, `.gitattributes`, the MCP files, `gamedevhub.json` and `hub_config.json` only the kit's own lines and entries are compared, so everything you added stays, such as a plugin of yours in `gamedevhub.json`. An `asset_hub` entry from before GameDevHub 2.0 becomes `plugins.asset-hub` with the same content. Documents you fill in, such as `DOCS/STATUS.md`, are yours from the first word you write in them.

The files as they were before the last change are kept beside that record. `--undo` puts them back once, except files changed again since then and a `game-asset-hub` registration that starts another copy than the one in your own folder. A project set up with 1.0.0 has no record; setup works it out from the 1.0.0 files in this repository's history, so use a full clone.

For another program, `--json` prints one JSON object. `--plan --json` includes an `id`; `--apply ID` writes only when that plan still fits.

Configure optional engine or media tools using the [installer references](docs/install/README.md). The CLI does not download those tools or bind accounts.

## 4. Connect live tools

| Harness | GameAssetHub wiring | Subagent isolation |
| --- | --- | --- |
| omp | `.omp/mcp.json` | Agent frontmatter has explicit `tools`, `mcp`, `skills` and `memory: false`. Only the Unreal explorer and QA roles have Unreal MCP; no subagent gets GameAssetHub. |
| Claude Code | `.mcp.json` | Agent `tools` is explicit; only Unreal explorer/QA allow the named Unreal server. No `memory` scope is declared, so persistent agent memory is off. |
| Codex | `.hub/codex/lead-mcp.toml` | Agent features restrict memory and supported capabilities. Parent MCP grants cannot be overridden per role. Load the snippet only in a separate, non-delegating Lead session. |
| Mixdog | `.hub/mixdog/game-asset-hub.json` | The project package declares boundaries, not per-agent MCP enforcement. Register the snippet with `add_mcp_server` only in a separate Lead-only project/session and keep memory disabled. |

The MCP command is `python -X pycache_prefix=<own folder>/pycache <own folder>/tools/GameAssetHub/mcp_server.py --config <project>/hub_config.json`, where your own folder is `~/.gamedevhub`. It is written only for that copy, never for a folder named with `--asset-hub-dir`. Use `--fetch never` to generate the registration without network access; MCP startup is then unchecked. Review absolute executable/config paths locally and approve connections in the harness only after inspecting the checkout. Allowlisting a server does not grant method-level isolation; limit write-capable methods server-side or do not expose that server to observers.

## 5. Open the dashboard

Run the command setup prints last. With the default folder, from the project root:

```sh
python ~/.gamedevhub/tools/GameDevHub/server.py --project .
```

It starts the server in the background if needed and opens `http://127.0.0.1:4174`. The dashboard finds the project's folders through `gamedevhub.json` in the project root; edit that file when documents or sources live somewhere else. It reads documentation, agent roles, source and optional QA records, and does not activate editor sessions.

## AI-driven setup

1. Identify the engine project and confirm the harness and desired optional integrations. If no engine project exists, return the exact creation step to the game owner. Do not invent design answers.
2. Run section 3 with `--plan` first and show the owner the files changed by both. Use `--take` only for files the owner chose. Use `--fetch never` only when requested or when there is no network, and say that MCP startup is then unverified.
3. Apply, inspect the diff, and tell the owner that `--undo` takes it back. Open the dashboard when enabled. Do not change global harness policy or send local paths or asset data to external services.
4. Report detected engine, files installed, guard/role limitations, any MCP approval still pending, and what was not verified in the live engine. For Unreal, follow the [day-one checklist](docs/ue-day1-checklist.md).
