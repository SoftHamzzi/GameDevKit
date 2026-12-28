# Installation references

For a fresh machine, install Python 3.11+, Git, the game engine and the chosen AI harness. Create the game project in the engine, then follow [BOOTSTRAP.md](../../BOOTSTRAP.md). Use the same setup CLI whether you run it yourself or ask an AI to run it.

| Install or configure | Reference |
| --- | --- |
| Python, Git and optional system tools | [Base tools](base-tools.md) · [Windows basics](windows-basics.md) |
| Engine software | [Unreal](engine-unreal.md) · [Unity](engine-unity.md) · [Godot](engine-godot.md) |
| Agent harness | [omp](../../harness/omp/README.md) · [Claude Code](../../harness/claude-code/README.md) · [Codex](../../harness/codex/README.md) · [Mixdog](../../harness/mixdog/README.md) |
| Blender and audio (optional) | [Blender workflow](../../core/art/blender-setup.md) · [Audio](audio.md) |
| Unreal project safeguards | [Day-one checklist](../ue-day1-checklist.md) |

## Step numbers

The Korean pages here and in `core/`, `engines/` and `harness/` number the setup work from 0 to 11 (`부트스트랩 N단계`, `BOOTSTRAP N`). `setup.py` now does most of it in one run:

| Step | Work | Where it happens now |
| --- | --- | --- |
| 0 | Python, Git, engine project | [BOOTSTRAP.md](../../BOOTSTRAP.md) section 0 |
| 1 | Engine adapter | Section 1, `--engine` |
| 2 | Project values and optional parts | Sections 1 and 2, `--on`, `--off` and `--values` |
| 3 | Personal preferences for the harness | Optional and by hand: `harness/<name>/install.py user` |
| 4, 5 | Agent files, rules, templates, values | Section 3, `setup.py` |
| 6 | Project tools; Blender and audio software | `setup.py` copies the tools; install the software from the pages above |
| 7 | MCP and language server | Section 4 and the harness README |
| 8 | Sign-in | The harness README |
| 9 | Checks | Section 3, `--plan`, and the harness README |
| 10, 11 | First status card, later changes | `DOCS/STATUS.md`; run `setup.py` again, or use the Setup page of GameDevHub |

Engine and dependency docs are reference material for the Lead. The one-command installer does not install the engine, change app permissions, authorize accounts, or run editor tests. GameDevHub dashboard and GameAssetHub installation and wiring are covered under [BOOTSTRAP.md](../../BOOTSTRAP.md).
