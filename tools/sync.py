"""Compare what the kit would write with what a project holds, write the agreed part, and take it back once.

Every file is a three-way question: `had` is what the kit wrote last time, `now` is what is on disk, `new` is
what the kit would write today. Nothing here knows about engines, AI tools or templates: setup.py renders.

What the kit wrote and the copies to go back to are kept in the person's own folder, never in the project: files
of a project can come from anybody, and these two decide what is removed and put back.
"""
from contextlib import suppress
import difflib
from hashlib import sha256
import json
import os
from pathlib import Path
from secrets import token_hex
import stat
import tempfile

RECORD = "installed.json"
JOURNAL = "undo.json"
VALUES = ".hub/values.json"
CHANGES = ("add", "update", "remove")
# Files the project writes in too. Only the kit's own lines or entries are compared and written.
LINES = {".gitignore", ".gitattributes"}
ENTRIES = {".mcp.json": "mcpServers", ".omp/mcp.json": "mcpServers", "gamedevhub.json": "", "hub_config.json": ""}
PLUGINS = "gamedevhub.json"  # Each plugin in it is an entry of its own, so a person can add others.
DIFF_LINES = 300
# In a tool's folder: Git's own data, and what Python and GameAssetHub keep there while they run.
NOT_THE_TOOL = {".git", "__pycache__", ".assethub"}
TOOL_FILES = 5000


class Refused(ValueError):
    """Nothing was written. `code` is for a program, the text for a person."""

    def __init__(self, code, text, **more):
        super().__init__(text)
        self.code, self.more = code, more


def own_folder(project, state=None):
    """The person's own folder. No project writes in it."""
    state = Path(state or os.environ.get("GAMEDEVHUB_HOME") or Path.home() / ".gamedevhub").expanduser().resolve()
    if state.is_relative_to(project):
        raise Refused("unsafe_path", f"GAMEDEVHUB_HOME must be outside the project: {state}")
    return state


def private(project, name, state=None):
    """What the person's own folder keeps for this project."""
    return own_folder(project, state) / "projects" / sha256(os.path.normcase(project).encode("utf-8", "surrogatepass")).hexdigest()[:16] / name


def is_link(path):
    """A link, or a junction of Windows. It is not followed to find out: it could lead to another computer."""
    try:
        info = os.lstat(path)
    except (OSError, ValueError):
        return False
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)


def found(folder, name, kind=Path.is_file):
    """A file below a folder of the project, or None. What lies behind a link is not there, and is not looked for."""
    path = folder
    for part in Path(name).parts:
        path /= part
        if is_link(path):
            return None
    return path if kind(path) else None


def under(project, value):
    path = project / value
    rel = Path(value)
    if rel.is_absolute() or rel.anchor or ".." in rel.parts or not rel.parts or ".git" in (p.casefold() for p in rel.parts):
        raise Refused("unsafe_path", f"Expected a project-relative directory or file: {value}")
    if any(is_link(project.joinpath(*rel.parts[:count + 1])) for count in range(len(rel.parts))) or path.resolve() != path:
        raise Refused("unsafe_path", f"Install paths must not traverse links: {path}")
    return path


def digest(data):
    """The same for Windows and Unix line ends: Git may change them without anyone touching the file."""
    return None if data is None else sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def json_data(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def json_object(data):
    try:
        value = json.loads(data.decode("utf-8-sig"))
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def read(path):
    if path.is_file():
        return path.read_bytes()
    if path.exists():
        raise Refused("unsafe_path", f"A folder is in the way: {path}")
    return None


def seal(folder, prepared=False):
    """One mark for all files of a tool, so that any change to it shows. None when there is no folder.

    The code Python prepares beside a program changes with use. It counts only when the tool is run with it.
    """
    marks, skip, waiting = [], NOT_THE_TOOL - ({"__pycache__"} if prepared else set()), [folder] if is_link(folder) or folder.is_dir() else []
    while waiting:
        at = waiting.pop()
        if is_link(at):  # What it leads to could change without this mark. It is not looked for.
            raise Refused("not_a_tool", f"The folder of a tool holds a link: {at}. Put the files themselves there.")
        if stat.S_ISDIR(os.lstat(at).st_mode):
            waiting += (at / name for name in os.listdir(at) if name not in skip)
            continue
        marks.append((at.relative_to(folder).as_posix(), digest(at.read_bytes())))
        if len(marks) > TOOL_FILES:
            raise Refused("not_a_tool", f"This folder holds too many files to be a tool's own: {folder}")
    return fingerprint(sorted(marks)) if marks else None


def read_record(store):
    """What the kit wrote last, as the bytes and what they say. Both are None when it did not."""
    data = read(store / RECORD)
    return data, None if data is None else json_object(data)


def settle(had, now, new):
    if now == new:
        return "same"
    if now == had:
        return "add" if now is None else "remove" if new is None else "update"
    return "yours" if new in (had, None) else "both"


def note(path, data, now=None, had=None):
    """What the record keeps about a file the kit writes over `now`. A line the project had by itself stays the project's."""
    if path in LINES:
        theirs = set(lines_of(now)[1]) - set((had or {}).get("lines", ()))
        return {"lines": [line for line in lines_of(data)[1] if line and line not in theirs]}
    if path in ENTRIES:
        inside = json_object(data)
        inside = inside[ENTRIES[path]] if ENTRIES[path] else inside
        return {"entries": {name: digest(json_data(value)) for name, value in spread(path, inside).items()}}
    return digest(data)


def renamed(path, data):
    """The project's `gamedevhub.json` with `asset_hub`, its name until GameDevHub 2.0, written as the plugin it is now. None when there is nothing to rename."""
    whole = json_object(data) if path == PLUGINS and data is not None else None
    if not whole or "asset_hub" not in whole or not isinstance(whole.get("plugins", {}), dict):
        return None
    old = whole.pop("asset_hub")
    whole["plugins"] = {"asset-hub": old, **whole.get("plugins", {})}
    return json_data(whole)


def spread(path, entries):
    if path != PLUGINS or not isinstance(entries.get("plugins"), dict):
        return entries
    return {name: value for name, value in entries.items() if name != "plugins"} | {f"plugins/{name}": value for name, value in entries["plugins"].items()}


def gather(path, entries):
    if path != PLUGINS:
        return entries
    plugins = {name.removeprefix("plugins/"): value for name, value in entries.items() if name.startswith("plugins/")}
    return {name: value for name, value in entries.items() if not name.startswith("plugins/")} | ({"plugins": plugins} if plugins else {})


def join(states):
    """One state for a shared file, from the states of the kit's lines or entries in it."""
    return next((state for state in ("both", *CHANGES, "yours") if state in states), "same")


def lines_of(data):
    text = (data or b"").decode("utf-8-sig", "surrogateescape")
    return text, text.splitlines()


def compare_lines(now, new, had):
    """Add the lines the kit has not written before, and take out the ones it no longer has."""
    (text, present), had = lines_of(now), set(had.get("lines", ()))
    new = [line for line in dict.fromkeys(lines_of(new)[1]) if line]
    missing = [line for line in new if line not in present]
    wanted, dropped = [line for line in missing if line not in had], had.difference(new).intersection(present)
    if not wanted and not dropped:
        return "yours" if missing else "same", None
    end = "\r\n" if "\r\n" in text else "\n"
    kept = end.join(line for line in present if line not in dropped).rstrip("\r\n")
    if not kept and not wanted:
        return "remove", None
    data = kept + (end * 2 if kept and wanted else "") + end.join(wanted) + end
    return "add" if now is None else "update", data.encode("utf-8", "surrogateescape")


def compare_entries(path, now, new, had):
    """`new` is None when the kit no longer writes this file: its untouched entries go, the project's stay."""
    inside, dropped = ENTRIES[path], new is None
    had = {"plugins/asset-hub" if path == PLUGINS and name == "asset_hub" else name: mark for name, mark in had.get("entries", {}).items()}
    new = {} if dropped else json_object(new)
    new = new.get(inside, {}) if inside else new
    whole = {} if now is None else json_object(now)
    here = whole if not inside or whole is None else whole.setdefault(inside, {})
    if not isinstance(here, dict) or path == PLUGINS and not isinstance(here.get("plugins", {}), dict):  # Somebody's unfinished edit. Only the person can say what to do with it.
        return ("yours", None) if dropped else ("both", json_data({inside: new} if inside else new))
    here, new = spread(path, here), spread(path, new)
    states = {name: settle(had.get(name), digest(json_data(here[name])) if name in here else None,
                           digest(json_data(new[name])) if name in new else None) for name in {**new, **had}}
    for name, state in states.items():
        if state in ("add", "update", "both"):
            here[name] = new[name]
        elif state == "remove":
            del here[name]
    if not inside:
        whole = here = gather(path, here)
    state = join(states.values())
    if state in CHANGES:
        state = "add" if now is None else "update" if here or len(whole) > bool(inside) else "remove"
    return state, None if state == "remove" else json_data(whole)


def compare(path, now, new, had, starter):
    """(state, what the kit's version of the file would hold)."""
    if path in LINES:
        return compare_lines(now, new, had or {})
    if path in ENTRIES:
        return compare_entries(path, now, new, had or {})
    state = settle(had, digest(now), digest(new))
    # A starter document is the project's own from the first word written in it.
    return "yours" if state == "both" and starter else state, new


def difference(now, new):
    """Rows of (mark, text): '=' in both, '-' only in the project's file, '+' only in the kit's, '~' lines left out."""
    old, text = ((data or b"").decode("utf-8-sig", "replace").splitlines() for data in (now, new))
    rows = []
    for line in list(difflib.unified_diff(old, text, n=2, lineterm=""))[2:]:
        if line.startswith("@@"):
            if rows:
                rows.append(["~", ""])
        else:
            rows.append(["=" if line[0] == " " else line[0], line[1:]])
    return rows[:DIFF_LINES] + ([["~", ""]] if len(rows) > DIFF_LINES else [])


def look(project, wanted, had, starters=()):
    """One row for every file the kit writes now or wrote last time."""
    rows = []
    for path in sorted({**wanted, **had}):
        now, new = read(under(project, path)), wanted.get(path)
        moved = renamed(path, now)
        state, data = compare(path, moved or now, new, had.get(path), path in starters)
        if moved and state in ("same", "yours"):
            state, data = "update", moved
        if new is not None or state != "same":  # `kept` is written when the person keeps their own version.
            rows.append({"path": path, "state": state, "now": now, "new": data, **({"kept": moved} if moved and state == "both" else {})})
    return rows


def fingerprint(*parts):
    return sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode("utf-8", "surrogatepass")).hexdigest()


def put(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{path.name}.{token_hex(4)}.kit-tmp")
    file = draft.open("xb")  # Never through a file or link that is already there.
    try:
        with file:
            file.write(data)
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)


def missing_folders(project, paths):
    """Folders that writing these files will make, the outermost first."""
    return sorted({parent.relative_to(project).as_posix() for path in paths for parent in path.parents
                   if parent.is_relative_to(project) and not parent.exists()})


def remove_empty(project, folders):
    for folder in sorted(folders, key=len, reverse=True):
        try:
            under(project, folder).rmdir()
        except OSError:
            pass  # Somebody keeps something in it.


def discard(folder):
    """Delete a folder of the kit's own. It leaves its place at once, or stays whole when a program still uses it."""
    if folder.exists():
        with tempfile.TemporaryDirectory(prefix=".old-", dir=folder.parent, ignore_cleanup_errors=True) as bin:
            os.replace(folder, Path(bin) / folder.name)


def write(project, store, rows, take, notes=(), record=None, folders=(), versions=None, bring=None):
    """Make one change: the files, the kit's own notes and the record. Returns the paths written.

    Everything carries what was there when the person looked: `now` of a row or note, the first half of `record`. If any
    of it differs, nothing is written. If a step fails, the steps before it are taken back. `bring` is for put_back.
    """
    chosen = set(take)
    if unknown := chosen - {row["path"] for row in rows if row["state"] == "both"}:
        raise Refused("not_a_choice", "Only a file that both sides changed can be chosen: " + ", ".join(sorted(unknown)))
    place, last = store / "next", store / "last"
    if place.exists():
        put_back(project, store, place, bring=bring)
        raise Refused("stale", "An earlier change was cut short. It was taken back now. Look at the changes again.")
    jobs = [row if row["state"] in CHANGES or row["path"] in chosen else {**row, "new": row["kept"]} for row in rows if row["state"] in CHANGES or row["path"] in chosen or "kept" in row]
    every = jobs + [row for row in notes if row["now"] != row["new"]]
    if any(read(under(project, row["path"])) != row["now"] for row in (*jobs, *notes)) or record and read(store / RECORD) != record[0]:
        raise Refused("stale", "Files changed while preparing. Look at the changes again.")
    if not every and (record is None or record[0] == record[1]):
        return []
    targets = [under(project, row["path"]) for row in every if row["new"] is not None]
    journal = {**(versions or {}), "folders": missing_folders(project, [*targets, *(under(project, folder) / "x" for folder in folders)]),
               "files": [{"path": row["path"], "saved": None if row["now"] is None else str(number), "after": digest(row["new"])} for number, row in enumerate(every)],
               "record": bool(record)}
    try:
        for number, row in enumerate(every):
            if row["now"] is not None:
                put(place / str(number), row["now"])
        if record and record[0] is not None:
            put(place / RECORD, record[0])
        put(place / JOURNAL, json_data(journal))  # From here on the change can be taken back, even after a power cut.
        for row in every:
            put(under(project, row["path"]), row["new"])
        remove_empty(project, {parent.as_posix() for row in jobs if row["new"] is None for parent in Path(row["path"]).parents if parent.name})
        for folder in folders:
            under(project, folder).mkdir(parents=True, exist_ok=True)
        if record:
            put(store / RECORD, record[1])
        if jobs:  # Otherwise what the person can take back stays the last change he saw.
            discard(last)
            if (store / "undo").exists():
                os.replace(store / "undo", last)
            os.replace(place, store / "undo")
    except BaseException:
        if last.exists() and not (store / "undo").exists():
            os.replace(last, store / "undo")
        with suppress(OSError):  # What is stuck now can still be put back with Undo.
            put_back(project, store, place)
        raise
    done = last if jobs else place
    with suppress(OSError):  # The change is made. A copy that cannot be deleted now does no harm.
        discard(done)
    return [row["path"] for row in jobs]


def journal_of(place):
    data = read(place / JOURNAL)
    return None if data is None else json_object(data)


def undo_record(store):
    """The change that can be taken back: one that was cut short, else the last one."""
    return journal_of(store / "next") or journal_of(store / "undo")


def put_back(project, store, place, always=(), bring=None):
    """Take back the change whose copies are in `place`. A file changed again since then stays as the person left it.

    `bring(path, saved, now)` gives what may come back of a saved copy. Without it that is all of it.
    """
    journal, back, kept, stuck = journal_of(place), [], [], None
    if journal is None:  # It was cut short before it began.
        discard(place)
        return {"restored": back, "kept": kept}
    for row in reversed(journal["files"]):
        path, saved = under(project, row["path"]), None if row["saved"] is None else (place / row["saved"]).read_bytes()
        now = read(path)
        if now == saved:
            continue
        if digest(now) != row["after"] and row["path"] not in always:
            kept.append(row["path"])
            continue
        before = bring(row["path"], saved, now) if bring else saved
        if now == before:
            continue
        try:
            put(path, before)
            if row["path"] not in always:
                back.append(row["path"])
        except OSError as error:
            stuck = error
    if stuck:
        raise stuck
    if journal["record"]:
        put(store / RECORD, read(place / RECORD))
    remove_empty(project, journal["folders"])
    discard(place)
    return {"restored": sorted(back), "kept": sorted(kept)}


def undo(project, store, bring=None):
    """Take back a change that was cut short, else the last one."""
    for place in (store / "next", store / "undo"):
        if journal_of(place) is not None:
            return put_back(project, store, place, always=(VALUES,), bring=bring)
    raise Refused("nothing_to_undo", "There is no change to take back")
