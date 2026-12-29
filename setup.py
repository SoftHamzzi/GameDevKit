#!/usr/bin/env python3
"""Put GameDevKit's project files into an existing engine project, and keep them up to date.

  setup.py --project DIR              write what is new; files you changed stay as they are
  setup.py --project DIR --plan       only show what would change
  setup.py --project DIR --undo       take the last change back
Run without options, it asks for the folder. GameDevHub's Setup page uses the same steps with --json.
"""
import argparse
from dataclasses import dataclass
from datetime import date
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
import render
import sync
from sync import Refused, json_data, under

PROTOCOL = 1  # GameDevHub reads what --json prints. Raise this when its shape changes.
ENGINES = ("unreal", "unity", "godot")
# For each AI tool, a file only this kit writes, then the folder the tool itself keeps, then its program.
HARNESSES = {"omp": (".omp/agents/heavy-worker.md", ".omp", "omp"),
             "claude-code": (".claude/agents/heavy-worker.md", ".claude", "claude"),
             "codex": (".codex/agents/heavy-worker.toml", ".codex", "codex"),
             "mixdog": (".hub/mixdog/SETUP_PROMPT.md", ".mixdog", "mixdog")}
PARTS = {"art": "3D art: the modeler role, Blender scripts and art documents",
         "audio": "Sound: the sound guide and licence notes",
         "lfs": "Large files: keep models, pictures and sounds in Git LFS",
         "multi-account": "Two accounts: omp moves to your second Claude account when the first is used up",
         "asset-hub": "GameAssetHub: look at and review models, pictures and sounds",
         "dashboard": "GameDevHub: tell the dashboard where this project keeps its files"}
OFF_AT_FIRST = {"audio", "lfs", "multi-account"}
# Both tools live in their own repositories. Setup keeps one copy of each in the person's own folder, for all projects:
# the AI tool runs what is there, so no project may bring it or change it.
ASSET_URL = "https://github.com/SoftHamzzi/GameAssetHub.git"
DASHBOARD_URL = "https://github.com/SoftHamzzi/GameDevHub.git"
VALUES_PATH = sync.VALUES
OLD_ASSET_HUB = ".hub/vendor/GameAssetHub"  # Where 1.0.0 put it, inside the project. It is not used any more.
FIRST_RELEASE = "1.0.0"  # The only one that kept no record of what it wrote.
FIRST_COMMIT = "ed02df2f97a1fff01cb2f64a0d846bb79059aa78"
ASSET_NAME = "game-asset-hub"
OMP_ADDON = "static/omp/game-asset-hub.js"  # Inside the GameAssetHub folder.
REGISTERED = {".omp/mcp.json": "mcpServers", ".mcp.json": "mcpServers", ".codex/config.toml": "mcp_servers"}  # Where a project tells an AI tool what to start.
CODEX_SNIPPET, MIXDOG_SNIPPET = ".hub/codex/lead-mcp.toml", ".hub/mixdog/game-asset-hub.json"  # What the person gives those two tools.
HUB_TABLE = re.compile(rf"""\s*\[\s*mcp_servers\s*\.\s*(["']?){ASSET_NAME}\1\s*[.\]]""")
JSON_SPACE = re.compile(r"[ \t\r\n]*")
LEFTOVER = re.compile(rb"\{\{(?:[A-Z][A-Z0-9_]*|(?:skill|rule):[a-z0-9-]+)\}\}")
SHARED_TOOLS = ("bug_index.py", "status_check.py", "frames_to_gif.py", "refactor_move_check.py",
                "arch_gate.py", "doc_rows.py", "delete_audit.py", "temp_delete.py")
GROUPS = (("documents", r"^DOCS/"), ("roles", r"/agents/"), ("workflow", r"/skills/|external-skills|workflow\.md$|SETUP_PROMPT"),
          ("rules", r"(?:^|/)(?:AGENTS|CLAUDE|RULES)\.md$|/(?:code-)?rules/|/hooks|/guards/|/extension"),
          ("settings", r"\.(?:json|toml|yml)$|^\.git"), ("tools", ""))


def version():
    """The newest heading of the change log, so a release names its version in one place."""
    return re.search(r"^## \[(\d+\.\d+\.\d+)\]", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)[1]


def detect_engine(project, engine=None, preferred=None):
    candidates = []
    nested = [p for p in project.iterdir() if not p.name.startswith(".") and not sync.is_link(p) and p.is_dir()]
    for folder in [project, *sorted(nested)]:
        names = [*(("unreal", p.name) for p in sorted(folder.glob("*.uproject"))), ("unity", "ProjectSettings/ProjectVersion.txt"), ("godot", "project.godot")]
        candidates.extend((kind, path) for kind, name in names if (path := sync.found(folder, name)))
    if preferred:
        path = Path(os.path.normpath(project / preferred))
        candidates = [(kind, p) for kind, p in candidates if p == path]
    candidates = [(kind, p) for kind, p in candidates if engine is None or kind == engine]
    if not candidates:
        raise Refused("no_engine", "No Unreal, Unity or Godot project in this folder or one folder below it. Create it in the engine first.")
    if len(candidates) > 1:
        choices = [p.relative_to(project).as_posix() for _, p in candidates]
        raise Refused("several_engines", "Several engine projects: " + ", ".join(choices) + ". Choose one with --engine-project.", choices=choices)
    return candidates[0]


def detect_harness(project):
    """The AI tool this project is set up for, else one that has a folder here, else one installed on this PC."""
    for index, found in enumerate((lambda path: sync.found(project, path), lambda path: sync.found(project, path, Path.is_dir), shutil.which)):
        if harness := next((name for name, signs in HARNESSES.items() if found(signs[index])), None):
            return harness
    raise Refused("no_harness", "No AI tool found. Choose one with --harness " + "/".join(HARNESSES), choices=list(HARNESSES))


def find_blender():
    path = os.environ.get("BLENDER_EXE") or shutil.which("blender")
    if path and Path(path).is_file():
        return Path(path).resolve().as_posix()
    if sys.platform == "win32" and (programs := os.environ.get("ProgramFiles")):
        installs = (Path(programs) / "Blender Foundation").glob("Blender */blender.exe")
        detected = max(installs, key=lambda p: tuple(int(v) for v in re.findall(r"\d+", p.parent.name)), default=None)
        if detected:
            return detected.as_posix()
    return None


def read_object(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise ValueError(f"Not readable as JSON: {path} ({error})") from error
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def values_for(project, engine, marker, overrides, blender):
    defaults = read_object(ROOT / f"examples/kit-values/{engine}.json")
    engine_root = marker.parent.parent if engine == "unity" else marker.parent
    project_dir = engine_root.relative_to(project).as_posix()
    name = marker.stem if engine == "unreal" else engine_root.name
    if engine == "godot":
        config = marker.read_text(encoding="utf-8-sig")
        if match := re.search(r'^config/name\s*=\s*"([^"\r\n]+)"\s*$', config, re.M):
            name = match[1]
    elif engine == "unity":
        settings = sync.found(engine_root, "ProjectSettings/ProjectSettings.asset")
        if settings and (match := re.search(r"^[ \t]*productName:[ \t]*(.+?)\s*$",
                                                      settings.read_text(encoding="utf-8-sig"), re.M)):
            name = match[1].strip("'\"") or name
    identifier = re.sub(r"[^a-zA-Z0-9_]", "_", name)
    if not identifier or identifier[0].isdigit():
        identifier = "Game_" + identifier
    defaults.update(PROJECT_ROOT=project.as_posix(), ENGINE_PROJECT_FILE=marker.relative_to(project).as_posix(),
                    GAME_TITLE=name, TODAY=date.today().isoformat(), BLENDER_EXE=blender or "blender",
                    DOC_LANGUAGE="English", AGENT_AUDIO_ENABLED="false", ENGINE_VERSION="not detected")
    if engine == "unreal":
        descriptor = read_object(marker)
        association = descriptor.get("EngineAssociation")
        if association:
            defaults["ENGINE_VERSION"] = str(association)
        module = next((str(m["Name"]) for m in descriptor.get("Modules", [])
                       if m.get("Type") == "Runtime" and re.fullmatch(r"\w+", str(m.get("Name")))), identifier)
        source = sync.found(engine_root, "Source", Path.is_dir)
        target = next((match[1] for p in (sorted(source.iterdir()) if source else ()) if (match := re.fullmatch(r"(\w*Editor)\.Target\.cs", p.name))), f"{module}Editor")
        defaults.update(UE_PROJECT_DIR=project_dir, UE_GAME_MODULE=module, EDITOR_TARGET=target,
                        UE_ROOT=os.environ.get("UE_ROOT", "UE_ROOT"))
    elif engine == "unity":
        if match := re.search(r"^m_EditorVersion:\s*(\S+)", marker.read_text(encoding="utf-8-sig"), re.M):
            defaults["ENGINE_VERSION"] = match[1]
        defaults.update(UNITY_PROJECT_DIR=project_dir, GAME_NAMESPACE=identifier,
                        SOURCE_GLOB="{{UNITY_PROJECT_DIR}}/Assets/**/*.cs", GAME_TEXT_GLOBS='"{{UNITY_PROJECT_DIR}}/Assets/**/*.cs"',
                        BUG_INDEX_CMD='python "{{TOOLS_DIR}}/bug_index.py" --src "{{UNITY_PROJECT_DIR}}/Assets" --ext .cs --comment //')
    else:
        if match := re.search(r'config/features\s*=\s*PackedStringArray\("([\d.]+)"', marker.read_text(encoding="utf-8-sig")):
            defaults["ENGINE_VERSION"] = match[1]
        defaults.update(GODOT_PROJECT_DIR=project_dir, GODOT_EXE=shutil.which("godot") or os.environ.get("GODOT_EXE", "godot"))
    example = read_object(ROOT / f"examples/kit-values/{engine}.json")
    own = {key for key, value in example.items() if defaults[key] == value and key not in overrides}
    defaults.update(overrides)
    if defaults["ENGINE_ID"] != engine or Path(os.path.normpath(project / defaults["ENGINE_PROJECT_FILE"])) != marker:
        raise ValueError("ENGINE_ID and ENGINE_PROJECT_FILE must describe the detected engine project")
    defaults.update(PROJECT_ROOT=project.as_posix(), ENGINE_PROJECT_FILE=marker.relative_to(project).as_posix())
    defaults[{"unreal": "UE_PROJECT_DIR", "unity": "UNITY_PROJECT_DIR", "godot": "GODOT_PROJECT_DIR"}[engine]] = project_dir
    return defaults, engine_root, own


def load_adapter(harness):
    source = ROOT / "harness" / harness / "install.py"
    spec = importlib.util.spec_from_file_location("hub_adapter", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rendered_files(harness, vals, off, project, engine_root, tools):
    adapter = load_adapter(harness)
    harness_files = adapter.project_files(vals, off, project) if harness == "mixdog" else adapter.project_files(vals, off)
    files = {path: text.encode("utf-8") for path, text in harness_files.items() if text}
    engine = vals["ENGINE_ID"]
    templates = ROOT / "templates/project"
    blocks = render.load([ROOT / "engines" / engine / "adapter.md", ROOT / "harness" / harness / "blocks.md"])
    ignore_values = vals | {key: "" for key in ("UE_PROJECT_DIR", "UNITY_PROJECT_DIR", "GODOT_PROJECT_DIR")
                           if vals.get(key) == "."}

    def fill(text, source, values=vals):
        return render.fill_values(render.fill_all(text, blocks), values, off, source)
    for path in sorted((templates / "DOCS").rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(templates).as_posix().removesuffix(".tmpl")
        if harness == "omp" and rel == "DOCS/HANDOVER.md":
            continue
        if (rel.startswith("DOCS/art/") and "art" in off) or (rel.startswith("DOCS/audio/") and "audio" in off):
            continue
        text = render.fill_values(path.read_text(encoding="utf-8"), vals, off, path)
        files[rel] = render.render_tokens(text, adapter.token_form).encode("utf-8")
    if "art" not in off:
        files[vals["STYLE_TOKENS_PATH"]] = (templates / "art/style_tokens.py").read_bytes()
        blender_tools = under(project, vals["BLENDER_TOOLS_DIR"])
        for path in sorted((ROOT / "tools/blender").glob("*.py")):
            files[(blender_tools / path.name).relative_to(project).as_posix()] = path.read_bytes()
    if "lfs" not in off:
        attributes = templates / "gitattributes.lfs.tmpl"
        files[".gitattributes"] = fill(attributes.read_text(encoding="utf-8"), attributes, ignore_values).encode("utf-8")
    ignore_source = templates / "gitignore.append"
    ignore = fill(ignore_source.read_text(encoding="utf-8"), ignore_source, ignore_values)
    ignore += "\n# Local GameDevKit data\n/.hub/vendor/\n/.hub/values.json\n/.hub/codex/\n/.hub/mixdog/game-asset-hub.json\n"
    ignore += "/hub_config.json\n/.assethub/\n"
    if harness == "omp":  # The add-on names a folder of this PC.
        ignore += f"/.omp/extensions/{ASSET_NAME}.js\n"
    files[".gitignore"] = ignore.encode("utf-8")
    for name in SHARED_TOOLS:
        files[(tools / name).relative_to(project).as_posix()] = (ROOT / "tools" / name).read_bytes()
    for path in sorted((ROOT / "engines" / engine / "tools").iterdir()):
        if not path.is_file() or path.name.startswith("test_"):
            continue
        target = engine_root / "Assets/Editor" if path.suffix == ".cs" else tools
        if engine == "godot":
            target /= "godot"
        payload = path.read_bytes()
        if LEFTOVER.search(payload):
            payload = fill(path.read_text(encoding="utf-8"), path).encode("utf-8")
        files[(target / path.name).relative_to(project).as_posix()] = payload
    return files


def git_run(git, *args):
    """Git with settings of our own only: none of this PC's or the user's, no program they name, no password, no redirect."""
    settings = {"core.hooksPath": os.devnull, "core.attributesFile": os.devnull, "core.fsmonitor": "false", "core.autocrlf": "false", "core.symlinks": "false",
                "core.longpaths": "true", "credential.helper": "", "submodule.recurse": "false", "advice.detachedHead": "false", "safe.directory": "*",
                "http.followRedirects": "false", "protocol.allow": "never", **{f"protocol.{url.split(':')[0]}.allow": "always" for url in (ASSET_URL, DASHBOARD_URL)}}
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM="1", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
               GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", GCM_INTERACTIVE="never")
    return subprocess.run([git, *(part for key, value in settings.items() for part in ("-c", f"{key}={value}")), *map(str, args)],
                          check=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=env).stdout


def releases(git, url):
    """The released versions of a repository, the newest last, each with the commit its tag names."""
    refs = dict(reversed(line.split("\t")) for line in git_run(git, "ls-remote", "--tags", "--", url).splitlines())
    found = {match[1]: refs.get(name + "^{}", commit) for name, commit in refs.items() if (match := re.fullmatch(r"refs/tags/v(\d+\.\d+\.\d+)", name))}
    if not found:
        raise ValueError(f"No released version yet: {url}")
    return {number: found[number] for number in sorted(found, key=lambda text: tuple(map(int, text.split("."))))}


def stage(git, url, number, commit, folder):
    """Download one release into a new folder: exactly the commit its tag names, checked before anything of it is used."""
    tag = f"refs/tags/v{number}"
    git_run(git, "init", "--quiet", "--template=", "--", folder)
    git_run(git, "-C", folder, "fetch", "--quiet", "--no-tags", "--no-recurse-submodules", "--depth", "1", "--", url, f"{tag}:{tag}")
    git_run(git, "-C", folder, "checkout", "--quiet", "--detach", commit)
    if git_run(git, "-C", folder, "rev-parse", "HEAD", tag + "^{commit}").split() != [commit, commit] or version_in(folder) != number:
        raise ValueError(f"The release {number} of {url} is not what it says")
    git_run(git, "-C", folder, "remote", "add", "origin", url)
    return folder


def version_in(folder):
    """The version a tool's folder says it is."""
    for name, pattern in (("VERSION", r"\s*(\d+\.\d+\.\d+)\s*\Z"), ("CHANGELOG.md", r"(?ms).*?^## \[(\d+\.\d+\.\d+)\]")):
        if (folder / name).is_file() and (match := re.match(pattern, (folder / name).read_text(encoding="utf-8", errors="replace"))):
            return match[1]
    return None


def check_tool(checkout, name, script):
    if not (checkout / script).is_file():
        raise ValueError(f"{checkout} is not a {name} folder: {script} is missing")


def get_tool(git, name, url, script, place, fetch):
    """Bring the person's copy of a tool to its newest release. The one there now stays until the new one is checked."""
    if fetch == "never" or fetch == "missing" and (place / script).is_file():
        return
    try:
        number, commit = list(releases(git, url).items())[-1]
        if (place / script).is_file() and version_in(place) == number:
            return
        place.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".new-", dir=place.parent, ignore_cleanup_errors=True) as new:
            staged, old = stage(git, url, number, commit, Path(new, name)), Path(new, "old")
            check_tool(staged, name, script)
            if place.exists():
                os.replace(place, old)
            try:
                os.replace(staged, place)
            except OSError:
                if old.exists():
                    os.replace(old, place)
                raise
    except subprocess.SubprocessError as error:
        raise Refused("no_download", f"Could not download {name}. Check the network, or leave it out with --off.", tool=name) from error


def own_hub(project, kept):
    """How the copy setup keeps is registered."""
    # Python would otherwise run prepared code that lies beside a program instead of the program.
    return {"command": "python", "args": ["-X", f"pycache_prefix={(kept.parents[1] / 'pycache').as_posix()}", (kept / "mcp_server.py").as_posix(),
                                          "--config", (project / "hub_config.json").as_posix()]}


def connect_asset_hub(files, project, engine, engine_root, vals, harness, kept, fetch="newest"):
    """Add what GameAssetHub needs to the kit's files. Returns the folders it looks into.

    `kept` is the copy setup keeps in the person's own folder, or None when the project uses another one. Only that copy is
    registered: an AI tool starts what is registered without asking, and in any other folder that can change unseen.
    """
    # GameAssetHub reads library paths from the folder of this file and refuses "..", so it sits at the project root.
    config = under(project, "hub_config.json")
    art = under(project, vals["SOURCE_ART_DIR"])
    audio = under(project, vals["SOURCE_AUDIO_DIR"])
    content = engine_root / {"unreal": "Content", "unity": "Assets", "godot": "assets"}[engine]
    directories = [art, audio, under(project, content.relative_to(project))]
    for i, path in enumerate(directories):
        if any(path.is_relative_to(other) or other.is_relative_to(path) for other in directories[:i]):
            raise ValueError("GameAssetHub source and content roots must not overlap")
    files[config.name] = json_data({"title": vals["GAME_TITLE"], "state_dir": ".assethub",
                                    "roots": {"SourceArt": art.relative_to(project).as_posix(), "SourceAudio": audio.relative_to(project).as_posix()},
                                    "engine": engine, "content": content.relative_to(project).as_posix()})
    if not kept:
        return directories
    server = own_hub(project, kept)
    # The hub's add-on for omp takes an answer to the running session, not through its input line. It ships with GameAssetHub
    # 1.7, so an older copy that will not be updated gets no line that names a missing file.
    if harness == "omp" and (fetch != "never" or (kept / OMP_ADDON).is_file()):
        files[f".omp/extensions/{ASSET_NAME}.js"] = f"export {{default}} from {json.dumps((kept / OMP_ADDON).as_posix(), ensure_ascii=False)};\n".encode("utf-8")
    if harness in {"omp", "claude-code"}:
        path = ".omp/mcp.json" if harness == "omp" else ".mcp.json"
        generated = json.loads(files.get(path, b"{}"))
        generated.setdefault("mcpServers", {})[ASSET_NAME] = server
        files[path] = json_data(generated)
    elif harness == "codex":
        files[CODEX_SNIPPET] += (f'\n[mcp_servers.{ASSET_NAME}]\ncommand = "python"\nargs = '
                                 + json.dumps(server["args"], ensure_ascii=False) + "\n").encode("utf-8")
    else:
        files[MIXDOG_SNIPPET] = json_data({"name": ASSET_NAME, "server": {"type": "stdio", **server}})
    return directories


def started(project, kept, entry):
    """What a registration starts, as it is written there, or None when it is to the letter what setup writes for the copy it keeps.

    One more option or variable can make the same program path run something else, so nothing is read out of it.
    """
    entry = dict(entry) if isinstance(entry, dict) else {}
    if entry.pop("type", "stdio") == "stdio" and entry == own_hub(project, kept):
        return None
    command, args = entry.get("command"), entry.get("args")
    words = [command, *(args if isinstance(args, list) else [])] if command else [entry.get("url") or "?"]
    return " ".join(map(str, words))


def other_hubs(project, kept, rows=(), take=()):
    """The registrations of a GameAssetHub other than the copy setup keeps, as they are once `rows` are written. Nothing they name is looked at."""
    found, written = [], {row["path"]: row["new"] for row in rows if row["state"] in sync.CHANGES or row["path"] in take}
    for path, key in REGISTERED.items():
        data = written[path] if path in written else at.read_bytes() if (at := sync.found(project, path)) else None
        try:
            settings = tomllib.loads((data or b"").decode("utf-8-sig")) if path.endswith(".toml") else sync.json_object(data or b"")
        except ValueError:  # Somebody's unfinished edit.
            continue
        servers = (settings or {}).get(key)
        if isinstance(servers, dict) and ASSET_NAME in servers and (runs := started(project, kept, servers[ASSET_NAME])):
            found.append({"path": path, "server": ASSET_NAME, "runs": runs})
    return found


def json_members(text, at):
    """(start, start of the value, end, name) of everything in the JSON object that opens at `at`."""
    decode = json.JSONDecoder().raw_decode

    def past(at):
        return JSON_SPACE.match(text, at).end()
    at = past(at + 1)
    while text[at] != "}":
        name, end = decode(text, at)
        value = past(past(end) + 1)
        end = decode(text, value)[1]
        yield at, value, end, name
        at = past(end)
        if text[at] == ",":
            at = past(at + 1)


def json_hubs(text):
    """Every registration of a GameAssetHub: from where to where to cut it out, and what it says. A name can be there twice."""
    for _, at, _, name in json_members(text, text.index("{")):
        if name == "mcpServers" and text[at] == "{":
            rows = list(json_members(text, at))
            for number, (start, value, end, name) in enumerate(rows):
                if name == ASSET_NAME:
                    start, stop = (start, rows[number + 1][0]) if number + 1 < len(rows) else (rows[number - 1][2] if number else at + 1, end)
                    yield start, stop, json.JSONDecoder().raw_decode(text, value)[0]


def without_table(text):
    """TOML without the tables of the GameAssetHub. Empty lines and comments behind them belong to what follows."""
    kept, waiting, cutting = [], [], False
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("["):
            kept += waiting
            waiting, cutting = [], bool(HUB_TABLE.match(line))
        if not cutting:
            kept.append(line)
        elif line.strip() and not line.lstrip().startswith("#"):
            waiting = []
        else:
            waiting.append(line)
    return "".join(kept + waiting)


def toml_rest(data):
    """The settings but for the GameAssetHub."""
    servers = data.get("mcp_servers", {})
    return {**data, "mcp_servers": {name: entry for name, entry in servers.items() if name != ASSET_NAME}}


def may_return(project, kept, path, saved, now):
    """What Undo may put back of a file, and what the registration that stays out of it starts.

    The program of another GameAssetHub can have changed since it was registered, and an AI tool starts it without a question.
    All else in the file comes back as it was. When the registration cannot be cut out of it, the file stays as it is now.
    """
    if saved is None or path not in (*REGISTERED, CODEX_SNIPPET, MIXDOG_SNIPPET):
        return saved, None
    toml = path.endswith(".toml")
    try:
        text = saved.decode("utf-8")
        data = (tomllib if toml else json).loads(text.removeprefix("\ufeff"))
    except ValueError:  # Somebody's unfinished edit. Finished, it would start what it names.
        return (now, "?") if ASSET_NAME.encode() in saved else (saved, None)
    if not isinstance(data, dict):
        return saved, None
    if path == MIXDOG_SNIPPET:
        runs = started(project, kept, data.get("server"))
        return (None, runs) if runs else (saved, None)
    if toml:
        servers = data.get("mcp_servers")
        entries = [servers[ASSET_NAME]] if isinstance(servers, dict) and ASSET_NAME in servers else []
    else:
        entries = [entry for _, _, entry in json_hubs(text)]
    runs = next(filter(None, (started(project, kept, entry) for entry in entries)), None)
    if not runs:
        return saved, None
    if toml:
        text = without_table(text)
        try:
            rest = tomllib.loads(text)
            if ASSET_NAME in rest.get("mcp_servers", {}) or toml_rest(rest) != toml_rest(data):  # Written in another way than as a table.
                return now, runs
        except ValueError:
            return now, runs
    else:
        while hub := next(json_hubs(text), None):
            text = text[:hub[0]] + text[hub[1]:]
    return text.encode("utf-8"), runs


def put_back_rule(project, kept):
    """`bring` for sync, and the list it fills with the registrations that stayed out."""
    withheld = []

    def bring(path, saved, now):
        data, runs = may_return(project, kept, path, saved, now)
        if runs:
            withheld.append({"path": path, "server": ASSET_NAME, "runs": runs})
        return data
    return bring, withheld


def asset_hub_folder(project):
    """The GameAssetHub that a file of the project names. Nothing there is opened: the project is not the one to decide."""
    config = read_object(path) if (path := sync.found(project, sync.PLUGINS)) else {}
    if renamed := sync.renamed(sync.PLUGINS, sync.json_data(config)):
        config = sync.json_object(renamed)
    hub = plugins.get("asset-hub") if isinstance(plugins := config.get("plugins"), dict) else None
    if isinstance(hub, dict) and isinstance(hub.get("server"), str):
        return Path(os.path.normpath(project / hub["server"])).parent
    return None


def first_release_record(project, saved, git):
    """The record 1.0.0 did not keep: run that very version on an empty copy with this project's values."""
    harness = next((name for name, signs in HARNESSES.items() if sync.found(project, signs[0])), None)
    marker = saved.get("ENGINE_PROJECT_FILE")
    if not harness or not isinstance(marker, str) or not under(project, marker).is_file():
        return None
    lead = {"omp": ".omp/AGENTS.md", "claude-code": "CLAUDE.md", "codex": "AGENTS.md", "mixdog": ".hub/mixdog/workflow.md"}[harness]
    lead, config = (path.read_text(encoding="utf-8", errors="replace") if (path := sync.found(project, name)) else "" for name in (lead, ".omp/config.yml"))
    there = {"art": sync.found(project, "DOCS/art/README.md"), "audio": sync.found(project, "DOCS/audio/NOTICE.md"),
             "lfs": "goes to Git LFS (`.gitattributes`)" in lead, "multi-account": "accountPolicies:" in config,
             "asset-hub": sync.found(project, "hub_config.json"), "dashboard": sync.found(project, "gamedevhub.json")}
    checkout = asset_hub_folder(project)
    record = {"kit": FIRST_RELEASE, "harness": harness, "off": [part for part, on in there.items() if not on], "files": {}, "defaults": {}}
    with tempfile.TemporaryDirectory(prefix="gamedevkit-") as folder:
        folder = Path(folder).resolve()
        try:
            if not (ROOT / ".git").exists():
                return record
            git_run(git, "-C", ROOT, "archive", "--format=zip", f"--output={folder / 'kit.zip'}", FIRST_COMMIT)
        except subprocess.CalledProcessError:
            return record  # A kit without its history cannot tell what 1.0.0 wrote, so every difference is asked about.
        with ZipFile(folder / "kit.zip") as archive:
            archive.extractall(folder / "kit")
        empty = folder / "project"
        (empty / marker).parent.mkdir(parents=True)
        shutil.copyfile(project / marker, empty / marker)
        # A folder outside the project is only written down, under a name of ours until then.
        stand_in = checkout and (empty / checkout.relative_to(project) if checkout.is_relative_to(project) else folder / "asset hub")
        sections = [part for part in record["off"] if part in render.SECTIONS]
        command = [sys.executable, "-B", folder / "kit/setup.py", "--project", empty, "--harness", harness, "--values", project / VALUES_PATH,
                   "--off", ",".join(sections), "--offline", *(("--asset-hub-dir", stand_in) if stand_in else ())]
        command += [f"--no-install-{part}" for part in ("asset-hub", "dashboard") if not there[part]]
        if subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"}).returncode:
            return record
        for path in empty.rglob("*"):
            name = path.relative_to(empty).as_posix()
            if path.is_file() and name not in (marker, VALUES_PATH):
                data = path.read_bytes().replace(empty.as_posix().encode("utf-8"), project.as_posix().encode("utf-8"))
                if checkout:
                    data = data.replace(stand_in.as_posix().encode("utf-8"), checkout.as_posix().encode("utf-8"))
                record["files"][name] = sync.note(name, data)
        example = read_object(folder / f"kit/examples/kit-values/{saved.get('ENGINE_ID')}.json")
        token_form = load_adapter(harness).token_form
        for key, text in example.items():
            text = render.render_tokens(render.PLACEHOLDER.sub(lambda found: saved.get(found[1], found[0]), text), token_form)
            if saved.get(key) == text:
                record["defaults"][key] = text
    return record


@dataclass
class Plan:
    project: Path
    store: Path
    engine: str
    harness: str
    known: dict
    off: set
    parts: list
    rows: list
    values: dict
    record: dict
    recorded: bytes | None
    tools: list
    downloads: list
    directories: list
    kept: Path  # The GameAssetHub in the person's own folder.
    custom: Path | None  # The one this project uses instead.
    blender: str | None
    id: str

    def shown(self):
        """What a person decides on. Reading it changes nothing."""
        undo = sync.undo_record(self.store)
        return {"protocol": PROTOCOL, "kit": version(), "installed": self.known.get("kit"), "id": self.id, "project": self.project.as_posix(),
                "engine": self.engine, "harness": self.harness, "harnesses": list(HARNESSES),
                "parts": [{"id": part, "on": part not in self.off, "text": PARTS[part]} for part in self.parts],
                "files": [{"path": row["path"], "state": row["state"], "group": group_of(row["path"]),
                           **({"diff": sync.difference(row["now"], row["new"])} if row["state"] == "both" else {})} for row in self.rows],
                "not_connected": self.custom and {"plugin": "asset-hub", "server": ASSET_NAME, "path": self.custom.as_posix()}, "left": other_hubs(self.project, self.kept, self.rows),
                "downloads": self.downloads, "undo": undo and {"from": undo.get("from"), "to": undo.get("to")}}


def group_of(path):
    return next(name for name, pattern in GROUPS if re.search(pattern, path))


def names(text):
    chosen = {name for name in (text or "").split(",") if name}
    if unknown := chosen - PARTS.keys():
        raise ValueError(f"Unknown part: {', '.join(sorted(unknown))}. Known: {', '.join(PARTS)}")
    return chosen


def supplied(saved, known, detected):
    """The names, paths and commands a project brings itself: not what setup would work out here, nor a default it gave before."""
    return {key: value for key, value in saved.items() if value not in (detected.get(key), known.get("defaults", {}).get(key))
            and key != "PROJECT_ROOT" and not (key == "TODAY" and re.fullmatch(r"\d{4}-\d\d-\d\d", str(value)))}


def chosen_hub(record):
    """The GameAssetHub folder a record uses because the person named it."""
    return None if "asset-hub" in record.get("off", ()) else record.get("folders", {}).get("asset-hub")


def make_plan(args):
    """Work out every file and compare it with the project. Writes nothing in the project."""
    project = Path(args.project).expanduser().resolve(strict=True)
    if not project.is_dir() or project.is_relative_to(ROOT) or ROOT.is_relative_to(project):
        raise Refused("unsafe_path", "Target must be a separate existing project directory")
    git = shutil.which("git")
    if not git:
        raise Refused("no_git", "Git was not found on PATH")
    own, store = sync.own_folder(project, args.state), sync.private(project, "setup", args.state)
    saved_now = sync.read(under(project, VALUES_PATH))
    saved = {} if saved_now is None else read_object(under(project, VALUES_PATH))
    recorded, known = sync.read_record(store)
    if args.update_tools and not known:
        raise Refused("not_set_up", "This project is not set up yet")
    known = known or (first_release_record(project, saved, git) if saved else None) or {}
    # A value the person never chose follows the kit's own, so a new release can change it.
    overrides = {key: value for key, value in saved.items() if known.get("defaults", {}).get(key) != value}
    overrides.update(read_object(Path(args.values)) if args.values else {})
    if args.engine_project:
        overrides.pop("ENGINE_ID", None)
        overrides["ENGINE_PROJECT_FILE"] = args.engine_project
    if args.engine and overrides.get("ENGINE_ID", args.engine) != args.engine:
        raise ValueError("--engine conflicts with ENGINE_ID in values")
    engine, marker = detect_engine(project, args.engine or overrides.get("ENGINE_ID"), overrides.get("ENGINE_PROJECT_FILE"))
    harness = args.harness or known.get("harness") or detect_harness(project)
    if harness not in HARNESSES:
        raise Refused("no_harness", "Choose --harness " + "/".join(HARNESSES), choices=list(HARNESSES))
    blender = find_blender()
    raw, engine_root, untouched = values_for(project, engine, marker, overrides, blender)
    vals, token_form = render.resolve_values(raw), load_adapter(harness).token_form
    if saved and not args.own_values and sync.digest(saved_now) != known.get("values"):  # They end up in what the AI tool reads and runs.
        detected = render.resolve_values(values_for(project, engine, marker, {}, blender)[0])
        if named := supplied(saved, known, {key: render.render_tokens(value, token_form) for key, value in detected.items()}):
            raise Refused("names_values", f"{VALUES_PATH} came with this project, or was changed since setup wrote it. It names:\n" + "\n".join(f"  {key} = {value}" for key, value in named.items())
                          + "\nIf that is right, run this again with --own-values. To do without it, delete that file.")
    accounts = harness == "omp" and not any(render.UNSET.search(vals.get(key, "<>")) for key in vals if key.startswith("ANTHROPIC_"))
    off = (set(known.get("off", OFF_AT_FIRST)) - names(args.on)) | names(args.off)
    parts = [part for part in PARTS if part != "multi-account" or accounts or part not in off]
    files = rendered_files(harness, vals, off, project, engine_root, under(project, vals["TOOLS_DIR"]))
    folders = known.get("folders", {})
    asset_dir, dashboard_dir = args.asset_hub_dir or folders.get("asset-hub"), args.dashboard_dir or folders.get("dashboard")
    kept = own / "tools/GameAssetHub"
    if asset_dir and Path(asset_dir).expanduser().resolve() == kept.resolve():
        asset_dir = None  # Who names setup's own copy goes back to it.
    checkout, dashboard = (Path(folder).expanduser().resolve() if folder else own / "tools" / name
                           for folder, name in ((asset_dir, "GameAssetHub"), (dashboard_dir, "GameDevHub")))
    custom = checkout if asset_dir and "asset-hub" not in off else None
    hub_seal = sync.seal(custom) if custom else None
    if "asset-hub" not in off and not args.asset_hub_dir:  # GameDevHub will run what is in this folder, so the person names it, not the project.
        if not asset_dir and (named := asset_hub_folder(project)) not in (None, checkout, project / OLD_ASSET_HUB):
            raise Refused("names_a_tool", f'gamedevhub.json names the GameAssetHub in {named}. Use that one in GameDevHub only, with --asset-hub-dir "{named}", '
                          f'or setup\'s own copy, which is also connected to the AI tool, with --asset-hub-dir "{kept}", or leave it out with --off asset-hub.')
        if asset_dir and hub_seal != known.get("asset_hub"):
            raise Refused("names_a_tool", f'The GameAssetHub in {checkout} changed since you named it. Name it again with --asset-hub-dir "{checkout}".')
    tools, directories = [], []
    if "asset-hub" not in off:
        directories = connect_asset_hub(files, project, engine, engine_root, vals, harness, None if custom else kept, args.fetch)
        tools.append(("GameAssetHub", ASSET_URL, checkout, asset_dir, "mcp_server.py"))
    if "dashboard" not in off:
        settings = {"name": vals["GAME_TITLE"], "engine": engine, "engine_dir": engine_root.relative_to(project).as_posix(), "docs": "DOCS"}
        if "asset-hub" not in off:
            server = checkout / "server.py"  # GameDevHub knows the copy setup keeps. Only one the person chose has to be named.
            settings["plugins"] = {"asset-hub": {**({"server": (server.relative_to(project) if server.is_relative_to(project) else server).as_posix()} if asset_dir else {}),
                                                 "config": "hub_config.json"}}
        files["gamedevhub.json"] = json_data(settings)
        tools.append(("GameDevHub", DASHBOARD_URL, dashboard, dashboard_dir, "server.py"))
    if unresolved := [name for name, data in files.items() if LEFTOVER.search(data)]:
        raise ValueError("Unresolved templates: " + ", ".join(unresolved))
    starters = {name for name in files if name.startswith("DOCS/") and not Path(name).name.startswith("_")} | {vals["STYLE_TOKENS_PATH"]}
    had = known.get("files", {})
    if custom:  # An earlier registration of such a copy is not the kit's to take out: the person hears of it and decides.
        had = had | {path: {"entries": {name: mark for name, mark in had[path]["entries"].items() if name != ASSET_NAME}}
                     for path in (row["path"] for row in other_hubs(project, kept)) if path in had}
    rows = sync.look(project, files, had, starters)
    if recorded is None:  # What 1.0.0 wrote is worked out, not remembered. Nothing is deleted on that alone.
        rows = [row | {"state": "both"} if row["state"] == "remove" else row for row in rows]
    values = {key: render.render_tokens(value, token_form) for key, value in vals.items()}
    record = {"kit": version(), "harness": harness, "off": sorted(off), "folders": {key: folder.as_posix() for key, folder, chosen in
              (("asset-hub", checkout, asset_dir), ("dashboard", dashboard, dashboard_dir)) if chosen}, "asset_hub": hub_seal,
              "defaults": {key: values[key] for key in sorted(untouched)}, "files": {name: sync.note(name, data, sync.read(under(project, name)), known.get("files", {}).get(name)) for name, data in sorted(files.items())}}
    values = {"path": VALUES_PATH, "now": saved_now, "new": json_data(values)}
    record["values"] = sync.digest(values["new"])
    downloads = [name for name, _, folder, chosen, script in tools if not chosen and not (folder / script).is_file()]
    mark = sync.fingerprint(downloads, record, *(sync.digest(data) for data in (recorded, saved_now, values["new"])),
                            [[row["path"], row["state"], sync.digest(row["now"]), sync.digest(row["new"])] for row in rows])
    return Plan(project, store, engine, harness, known, off, parts, rows, values, record, recorded, tools, downloads, directories, kept, custom, blender, mark)


def get_tools(plan, fetch):
    for name, url, folder, chosen, script in plan.tools:
        if not chosen:
            get_tool(shutil.which("git"), name, url, script, folder, fetch)
        elif fetch != "never":
            check_tool(folder, name, script)


def apply_plan(plan, take, fetch):
    """Get the two tools first: without them, or when the plan no longer fits, the project stays as it was."""
    get_tools(plan, fetch)
    folders = [path.relative_to(plan.project).as_posix() for path in plan.directories]
    bring, withheld = put_back_rule(plan.project, plan.kept)
    versions = {"from": plan.known.get("kit"), "to": version(), "asset_hub": connected(plan)}
    try:
        return sync.write(plan.project, plan.store, plan.rows, take, [plan.values], (plan.recorded, json_data(plan.record)), folders, versions, bring)
    except Refused as problem:  # An earlier change that was cut short was taken back.
        raise Refused(problem.code, " ".join([str(problem), *map(not_put_back, withheld)]), **problem.more) from None


def hub_mark(project, folder, prepared=False):
    if folder.is_relative_to(project):
        under(project, folder.relative_to(project).as_posix())  # Not by way of a link.
    return sync.seal(folder, prepared)


def connected(plan):
    """The GameAssetHub folder connected before this change, with the mark of the program in it, so that --undo connects no other one."""
    if folder := chosen_hub(plan.known):
        return {"folder": folder, "mark": plan.known["asset_hub"], "prepared": False}
    folder = asset_hub_folder(plan.project) or plan.project / OLD_ASSET_HUB
    if plan.recorded is None and folder.is_relative_to(plan.project):  # As 1.0.0 connected it: Python also runs the prepared code in there.
        return {"folder": folder.as_posix(), "mark": hub_mark(plan.project, folder, True), "prepared": True}
    return None


def take_back(project, store, kept):
    """Undo the last change. A program that was connected before is connected again only if it is still the same one."""
    journal = sync.journal_of(store / "next") or sync.journal_of(store / "undo") or {}
    if (hub := journal.get("asset_hub")) and hub["folder"] != chosen_hub(sync.read_record(store)[1] or {}):
        if hub_mark(project, Path(hub["folder"]), hub["prepared"]) != hub["mark"]:
            raise Refused("changed_tool", f"The GameAssetHub in {hub['folder']} changed since it was connected, so nothing was put back.", folder=hub["folder"])
    bring, withheld = put_back_rule(project, kept)
    return {**sync.undo(project, store, bring), "withheld": withheld}


def not_put_back(row):
    return (f"Not put back: {ASSET_NAME} in {row['path']}, which starts {row['runs']}. That is not exactly how setup registers the copy in your own folder, "
            "and your AI tool would run it without asking, even if it has changed.")


def tell_left(left):
    for row in left:
        print(f"Left alone: {ASSET_NAME} in {row['path']} starts {row['runs']}. That is not exactly how setup registers the copy in your own folder, "
              "so when that file changes, your AI tool runs the new one without asking. To stop that, delete the entry.")


def tell(plan, args):
    """The plan in words."""
    before = plan.known.get("kit")
    print(f"GameDevKit {version()} for {plan.engine} and {plan.harness} ({'now ' + before if before else 'not set up yet'}); Blender: {plan.blender or 'not found'}")
    for state, words in (("add", "New"), ("update", "Updated"), ("remove", "No longer needed"), ("both", "Changed by you and by the kit"), ("yours", "Yours, left alone")):
        if found := [row["path"] for row in plan.rows if row["state"] == state]:
            print(f"{words} ({len(found)}):", *(found if state != "add" or before else [f"{many} {name}" for name, _ in GROUPS if (many := sum(group_of(path) == name for path in found))]), sep="\n  ")
    if not any(row["state"] in (*sync.CHANGES, "both") for row in plan.rows):
        print("Nothing to change.")
    elif left := [row["path"] for row in plan.rows if row["state"] == "both" and row["path"] not in args.take]:
        print(f"Your version stays in {len(left)} file(s). Use --take PATH for the kit's version.")
    if plan.custom:
        print(f"Not connected to your AI tool: the GameAssetHub in {plan.custom}. When its files change, the AI tool would run them without asking. GameDevHub still shows it.\n"
              f'To connect the copy setup keeps in your own folder instead: --asset-hub-dir "{plan.kept}"')
        if plan.harness in ("codex", "mixdog"):
            print(f"If you gave your AI tool the {ASSET_NAME} snippet of an earlier setup, take it out there.")
    tell_left(other_hubs(plan.project, plan.kept, plan.rows, args.take))


def run(args):
    if args.undo:
        project = Path(args.project).expanduser().resolve(strict=True)
        kept = sync.own_folder(project, args.state) / "tools/GameAssetHub"
        done = take_back(project, sync.private(project, "setup", args.state), kept)
        done["left"] = other_hubs(project, kept)
        if not args.json:
            print(f"Took back {len(done['restored'])} file(s).")
            if done["kept"]:
                print("Changed since then, so left alone:", *done["kept"], sep="\n  ")
            for row in done["withheld"]:
                print(not_put_back(row))
            tell_left(done["left"])
        return done
    plan = make_plan(args)
    if args.plan:
        if not args.json:
            tell(plan, args)
        return plan.shown()
    if args.update_tools:
        get_tools(plan, "newest")
        if not args.json:
            print("The newest releases are in place.")
        return {"written": []}
    if args.apply and args.apply != plan.id:
        raise Refused("stale", "Files changed since you looked. Look at the changes again.")
    if not args.json:
        tell(plan, args)
        if args.wizard and input("Write these? [Y/n]: ").strip().lower() not in ("", "y", "yes"):
            return {"written": []}
    written = apply_plan(plan, args.take, args.fetch)
    if not args.json:
        print(f"Wrote {len(written)} file(s)." + (" Take it back with --undo." if written else ""))
        for name, _, folder, _, script in plan.tools:
            if name == "GameDevHub":
                print(f'Dashboard: python "{folder / script}" --project "{plan.project}"')
        if plan.harness in ("codex", "mixdog") and "asset-hub" not in plan.off and not plan.custom:
            print("GameAssetHub: a setup snippet for the main agent only is in .hub/" + plan.harness)
        if args.fetch == "never" and plan.tools:
            print("The folders of GameAssetHub and GameDevHub were not downloaded or checked.")
    return {"written": written}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", help="folder of an existing game project (left out: asks)")
    parser.add_argument("--engine", choices=ENGINES, help="found by itself when left out")
    parser.add_argument("--engine-project", help="the engine's project file, when there are several")
    parser.add_argument("--harness", choices=tuple(HARNESSES), help="your AI tool; found by itself when left out")
    parser.add_argument("--values", help="JSON file with your own names and paths")
    parser.add_argument("--own-values", action="store_true", help=f"use the names, paths and commands in the project's {VALUES_PATH} although setup did not write them on this PC")
    every = "\n".join(f"{name}: {text}" for name, text in PARTS.items())
    parser.add_argument("--on", help="parts to add, separated by commas. " + every.replace("\n", "; "))
    parser.add_argument("--off", help="parts to leave out, separated by commas")
    parser.add_argument("--asset-hub-dir", help="a GameAssetHub folder you already have; GameDevHub uses it as it is, but only the copy in your own folder is connected to the AI tool")
    parser.add_argument("--dashboard-dir", help="a GameDevHub folder you already have; it is used as it is")
    parser.add_argument("--fetch", choices=("newest", "missing", "never"), default="newest",
                        help="when to download GameAssetHub and GameDevHub into your own folder (default: the newest release every time)")
    parser.add_argument("--take", action="append", default=[], metavar="PATH", help="use the kit's version of a file you both changed (repeatable)")
    parser.add_argument("--state", metavar="DIR", help="your own folder for the two programs, what setup wrote and the copies for --undo (default: GAMEDEVHUB_HOME, else ~/.gamedevhub)")
    parser.add_argument("--json", action="store_true", help="print one JSON object for another program")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--plan", action="store_true", help="show what would change and write nothing")
    action.add_argument("--apply", metavar="ID", help="write only if the plan with this id still fits")
    action.add_argument("--undo", action="store_true", help="take the last change back")
    action.add_argument("--update-tools", action="store_true", help="get the newest GameAssetHub and GameDevHub, and leave the project's files as they are")
    args = parser.parse_args(argv)
    args.wizard = not args.project
    try:
        if args.wizard:
            if args.json or not sys.stdin.isatty():
                parser.error("--project is required without an interactive terminal")
            args.project = input("Folder of your game project: ").strip().strip('"') or "."
        done = run(args)
    except (OSError, ValueError, render.ContractError, subprocess.SubprocessError, EOFError) as exc:
        if args.json:
            print(json.dumps({"problem": {"code": getattr(exc, "code", "failed"), "text": str(exc), **getattr(exc, "more", {})}}, ensure_ascii=False))
        else:
            print(f"GameDevKit setup: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(done, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
