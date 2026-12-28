#!/usr/bin/env python3
"""Install one folder from another repository into a project, by the same rules as the kit's own files (sync.py).

GameDevHub uses this for skills that are released on their own. `--new` is a zip of the folder as released. Each
`--into` names a folder in the project and the zip of the release it holds now, or - when it holds none.

    python tools/pack.py --project GAME --name my-skill --new v2.zip --into .claude/skills/my-skill v1.zip --plan
"""
import argparse
import json
from pathlib import Path
import sys
import zipfile

import sync
from sync import Refused

PROTOCOL = 1  # GameDevHub reads what this prints. Raise this when its shape changes.


def unpack(path):
    with zipfile.ZipFile(path) as packed:
        return {item.filename: packed.read(item) for item in packed.infolist() if not item.is_dir()}


def run(args):
    project = Path(args.project).resolve(strict=True)
    store = sync.private(project, args.name, args.state)
    if args.undo:
        return sync.undo(project, store)
    new, wanted, had = unpack(args.new), {}, {}
    for folder, before in args.into:
        wanted.update({f"{folder}/{name}": data for name, data in new.items()})
        had.update({f"{folder}/{name}": sync.digest(data) for name, data in (unpack(before) if before != "-" else {}).items()})
    rows = sync.look(project, wanted, had)
    mark = sync.fingerprint([[row["path"], row["state"], sync.digest(row["now"]), sync.digest(row["new"])] for row in rows])
    if args.plan:
        return {"protocol": PROTOCOL, "id": mark, "files": [
            {"path": row["path"], "state": row["state"], **({"diff": sync.difference(row["now"], row["new"])} if row["state"] == "both" else {})} for row in rows]}
    if args.apply != mark:
        raise Refused("stale", "Files changed since you looked. Look at the changes again.")
    return {"written": sync.write(project, store, rows, args.take)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", required=True, help="folder of the game project")
    parser.add_argument("--name", required=True, help="what is installed; its copies for --undo are kept under this name")
    parser.add_argument("--state", metavar="DIR", help="your own folder for those copies (default: GAMEDEVHUB_HOME, else ~/.gamedevhub)")
    parser.add_argument("--new", metavar="ZIP", help="the folder as released")
    parser.add_argument("--into", nargs=2, action="append", default=[], metavar=("FOLDER", "ZIP"), help="where it goes, and what is there now (repeatable)")
    parser.add_argument("--take", action="append", default=[], metavar="PATH", help="use the new version of a file that both sides changed (repeatable)")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--plan", action="store_true", help="show what would change and write nothing")
    action.add_argument("--apply", metavar="ID", help="write only if the plan with this id still fits")
    action.add_argument("--undo", action="store_true", help="take the last change back")
    args = parser.parse_args(argv)
    if not args.undo and not (args.new and args.into):
        parser.error("--new and --into are required")
    try:
        done = run(args)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print(json.dumps({"problem": {"code": getattr(error, "code", "failed"), "text": str(error)}}, ensure_ascii=False))
        return 1
    print(json.dumps(done, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
