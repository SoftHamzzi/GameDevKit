# Changelog

## [1.2.1] - 2026-12-30

Your AI spends less on the same work, and the kit knows about ArtHarness.

- The lead uses the cheapest agent that can do the job: new features go to the worker, the heavy worker is for root causes, planning and changes across modules, and a report that carries evidence is not checked again.
- Many things of one kind, such as assets or screens, are checked by one script instead of picture after picture.
- ArtHarness is an optional skill the kit does not install: get it from GameDevHub's Setup page, or follow its README. With it installed, its six stops lead the art work and the kit's art pages are the making detail. With omp, the modeler is now allowed to read it. Run setup again to get this.

## [1.2.0] - 2026-12-29

Review goes on less, and your AI asks you through the asset hub.

- omp: setup adds the add-on of GameAssetHub 1.7 (`.omp/extensions/game-asset-hub.js`, kept out of Git), so an answer you give in the hub reaches the running session and what you are typing stays. Run setup again to get it.
- With the asset hub on, the lead rules send decisions to the hub's question page instead of the chat.
- Review fails only for what matters: lasting harm, a conflict with 확정 design, a plan that would build the wrong thing, a wrong result seen in ordinary play, or a broken rule or build. Weak tests and small gaps are notes. After two rounds, one confirm round may check fixes that were already named; there is never a fourth.
- Workers read source in small ranges and report `partial` instead of waiting on each other. A long-idle agent is not woken for work the files already describe.
- 3D: ornament that does not change the outline goes into normal and AO maps, and a part that opens in the game shows a modelled inside. Custom normals are triangulated on the export copy.
- Unreal: `rebuild_editor.ps1 -Windowless` starts the editor without a window, for work that must not take over your screen.

## [1.1.0] - 2026-12-28

The kit is now the pack of files that **GameDevHub installs and updates**. Open the Setup page in GameDevHub 2.0.0 or later, or use the command line as before.

- Running setup again updates a project. It remembers what it wrote, so it can tell a file you changed from one you did not: yours stay, the rest is updated, and a file you both changed waits for your choice.
- Projects set up with 1.0.0 are recognised. Their untouched files are updated like any other.
- `--plan` shows what would change, `--take PATH` uses the kit's version of a file, `--undo` takes the last change back. They replace `--verify` and `--force`.
- What setup wrote and the copies for `--undo` are kept in your own folder (`~/.gamedevhub`, or `--state DIR`), not in the project. A record that came with a project removes and restores nothing.
- Only the GameAssetHub in your own folder is connected to your AI tool. One you name with `--asset-hub-dir` is used by GameDevHub alone, because an AI tool would run a changed program without asking; setup says so, and how to go back to your own copy. A connection to another one that is already in the project is left alone and named. `--undo` does not bring one back: the rest of the file returns, and setup names what it left out.
- An asset hub that only the project names is not used. You name it once with `--asset-hub-dir`, and again when it changed. `--undo` does not bring back one that changed either, and a folder with a link in it is refused.
- Names, paths and commands that came with the project in `.hub/values.json` are listed and wait for `--own-values`. A value is one line and cannot become code in the files it is written into.
- GameAssetHub and GameDevHub are kept in your own folder, one copy for all your projects. A release is downloaded beside the old one, checked, and then takes its place. `--update-tools` updates only them. The `.hub/vendor/` folder of 1.0.0 is not used any more, and you can delete it.
- `--on` and `--off` turn parts on and off, now including the asset hub and the dashboard. They replace `--install-...` and `--no-install-...`, and the choice is remembered. Files of a part you leave out are removed when you did not change them.
- The AI tool is found by itself. `--fetch never` replaces `--offline`.
- A default of the kit, such as which model a role uses, follows the kit when it changes. A value you chose stays.
- `--json` and `--apply ID` are for other programs, such as GameDevHub.
- The hubs GameDevHub shows are plugins in `gamedevhub.json`. Setup writes `"plugins": {"asset-hub": {...}}` where it wrote `"asset_hub": {...}`, and changes a line that is already there, also one you wrote yourself, without changing what it says. Other plugins you add are left alone.
- `tools/pack.py` installs and updates one folder that is released in a repository of its own, by the same rules. GameDevHub uses it for optional skills.
- Rules: research first. Before work on a technique, genre, view, mechanic or art style the project has no note on, it is researched and written up under `DOCS/plan/research/`; design questions about a rule or mechanic show two or three cases from other games.

## [1.0.0] - 2026-12-24

First version under its own name. The installer (`setup.py`, `bootstrap.ps1`, `BOOTSTRAP.md`), agent roles, skills, rules, engine guides and templates moved here from [GameDevHub](https://github.com/SoftHamzzi/GameDevHub), which is now the dashboard alone.

**If you set up a project with the old kit:** run `setup.py` again from this repository, check the new files, then remove the old ones by hand. [BOOTSTRAP.md](BOOTSTRAP.md#1-choose-what-to-install) lists them.

- The dashboard is no longer copied into the project. Setup fetches the latest releases of GameDevHub and GameAssetHub into `.hub/vendor/`, or uses folders you name with `--dashboard-dir` and `--asset-hub-dir`.
- Setup writes `gamedevhub.json`, which tells the dashboard where the project's folders are.
- Fixed: GameAssetHub refused the `hub_config.json` that setup wrote, so neither its MCP server nor its page could start. The file is now in the project root and names the engine's content folder.
- `--no-install-dashboard` leaves the dashboard out.
- The guides no longer refer to notes that are not in this repository, and the old setup step numbers are explained in [docs/install](docs/install/README.md#step-numbers).
