# Changelog

## [1.0.0] - 2026-12-24

First version under its own name. The installer (`setup.py`, `bootstrap.ps1`, `BOOTSTRAP.md`), agent roles, skills, rules, engine guides and templates moved here from [GameDevHub](https://github.com/SoftHamzzi/GameDevHub), which is now the dashboard alone.

**If you set up a project with the old kit:** run `setup.py` again from this repository, check the new files, then remove the old ones by hand. [BOOTSTRAP.md](BOOTSTRAP.md#1-choose-what-to-install) lists them.

- The dashboard is no longer copied into the project. Setup fetches the latest releases of GameDevHub and GameAssetHub into `.hub/vendor/`, or uses folders you name with `--dashboard-dir` and `--asset-hub-dir`.
- Setup writes `gamedevhub.json`, which tells the dashboard where the project's folders are.
- Fixed: GameAssetHub refused the `hub_config.json` that setup wrote, so neither its MCP server nor its page could start. The file is now in the project root and names the engine's content folder.
- `--no-install-dashboard` leaves the dashboard out.
- The guides no longer refer to notes that are not in this repository, and the old setup step numbers are explained in [docs/install](docs/install/README.md#step-numbers).
