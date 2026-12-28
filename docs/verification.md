# Verification

Run the standard-library suites from the repository root:

```sh
python -B core/guards/test_destructive.py
python -B -m unittest discover -s tools -p 'test_*.py'
python -B harness/codex/test_pattern_rules.py
python -B -m unittest discover -s engines/unreal/tools -p 'test_*.py'
python -B -m unittest discover -s engines/unity/tools -p 'test_*.py'
```

`tools/test_setup.py` creates twelve independent temporary projects, one for each engine/harness pairing. It runs setup without the network and a second plan that must find nothing to change, parses the installed asset config/registration, checks for leftover placeholders, and checks the dashboard's `gamedevhub.json`. Updating is tested with a copy of the kit whose files differ: every file state, a plan that no longer fits, undo, a failed write, paths outside the project, and projects set up with 1.0.0 (this needs the `v1.0.0` tag). A record or an undo that came with a project, an asset hub only the project names, and a network address are tested to do nothing. So are values the project brings, links, and an asset hub that changed before an undo. In every AI tool's format, only the asset hub in the person's own folder is registered, and a registration of another one stays and is named. Fetching a release is tested against a local Git repository. It does not start a real MCP process, editor, or dashboard.

Before release, review the tracked output for private names, local paths, credential-shaped strings, cached files and unintended examples. Run `python -B tools/make_release_zip.py --dry-run --strict-links` to check the packaged file set. Before shipping a game, verify live MCP permissions in the chosen harness, exercise real editor and packaged flows, and retain human approval for presentation and feel.
