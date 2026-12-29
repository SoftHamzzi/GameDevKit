import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import setup
import sync
STATE = tempfile.TemporaryDirectory(prefix='kit state ')
os.environ['GAMEDEVHUB_HOME'] = STATE.name  # Never the folder of the person who runs the tests.
OWN_HUB = Path(STATE.name).resolve() / 'tools/GameAssetHub'
LEFTOVER = re.compile(rb'\{\{(?:[A-Z][A-Z0-9_]*|(?:skill|rule):[a-z0-9-]+)\}\}')
ENGINES = {'unreal': ('Game/Sample.uproject', '{"EngineAssociation":"5.9"}', 'Game/Content'),
           'unity': ('ProjectSettings/ProjectVersion.txt', 'm_EditorVersion: 6000.3.1f1\n', 'Assets'),
           'godot': ('Game/project.godot', 'config/features=PackedStringArray("4.5")\n', 'Game/assets')}
HARNESSES = {'omp': '.omp/mcp.json', 'claude-code': '.mcp.json',
             'codex': '.hub/codex/lead-mcp.toml', 'mixdog': '.hub/mixdog/game-asset-hub.json'}


def command(*args, cwd=ROOT):
    return subprocess.run([sys.executable, '-B', *map(str, args)], cwd=cwd, text=True,
                          capture_output=True, encoding='utf-8', env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})


def fixture(root, engine):
    marker, body, content = ENGINES[engine]
    path = root / marker
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding='utf-8')
    return marker, content


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def contents(project):
    return {path.relative_to(project).as_posix(): path.read_bytes() for path in project.rglob('*') if path.is_file()}


def store(project):
    return sync.private(project, 'setup')


def git(folder, *args):
    subprocess.run(['git', '-C', str(folder), '-c', 'user.name=t', '-c', 'user.email=t@example.com', *args], check=True, capture_output=True)


def registered(project, harness):
    """What the kit gives this AI tool to start as the asset hub."""
    path = project / HARNESSES[harness]
    if not path.exists():
        return None
    if harness == 'codex':
        return tomllib.loads(path.read_text(encoding='utf-8')).get('mcp_servers', {}).get('game-asset-hub')
    if harness == 'mixdog':
        spec = read_json(path)
        return spec['server'] if spec['name'] == 'game-asset-hub' else None
    return read_json(path).get('mcpServers', {}).get('game-asset-hub')


class Online:
    """Repositories on this PC that stand in for the two tools on GitHub."""

    def __init__(self, home):
        self.folders = {name: home / f'online/{name}' for name in ('GameAssetHub', 'GameDevHub')}
        for folder in self.folders.values():
            folder.mkdir(parents=True)
            git(folder, 'init')

    def release(self, name, version, tag=None, **files):
        folder = self.folders[name]
        for path, text in {'VERSION': version + '\n', 'server.py': f'# {version}\n', 'mcp_server.py': '', **files}.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(text, encoding='utf-8', newline='\n')
        git(folder, 'add', '.')
        git(folder, 'commit', '-m', version)
        git(folder, 'tag', *(('-a', '-m', version) if version.endswith('0') else ()), tag or f'v{version}')

    def used(self):
        return mock.patch.multiple(setup, ASSET_URL=self.folders['GameAssetHub'].as_uri(), DASHBOARD_URL=self.folders['GameDevHub'].as_uri())


def link(path, target):
    """A folder that is really another one."""
    if os.name == 'nt':  # A junction needs no special right.
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(path), str(target)], check=True, capture_output=True)
    else:
        path.symlink_to(target)


def append(path, text):
    with open(path, 'a', encoding='utf-8', newline='') as file:
        file.write(text)


class SetupTests(unittest.TestCase):
    def matrix(self, engine, harness):
        with tempfile.TemporaryDirectory(prefix='hub setup ') as tmp:
            project = Path(tmp)
            marker, content = fixture(project, engine)
            overrides = project / 'options.json'
            overrides.write_text('{"TOOLS_DIR":"Pipeline Tools","GAME_TITLE":"Observatory"}', encoding='utf-8')
            checkout, dashboard = OWN_HUB, project.parent / 'offline dashboard'
            args = (ROOT / 'setup.py', '--project', project, '--engine', engine, '--harness', harness,
                    '--values', overrides, '--fetch', 'never', '--dashboard-dir', dashboard)
            outcome = command(*args)
            self.assertEqual(outcome.returncode, 0, outcome.stderr + outcome.stdout)
            self.assertFalse(checkout.exists())
            data = read_json(project / '.hub/values.json')
            self.assertEqual(data['ENGINE_PROJECT_FILE'], marker)
            config = project / 'hub_config.json'
            hub = read_json(config)
            self.assertEqual(hub['title'], 'Observatory')
            # The hub refuses ".." and overlapping folders: engine content is named once, outside the libraries.
            self.assertEqual(hub['roots'], {'SourceArt': 'SourceArt', 'SourceAudio': 'SourceAudio'})
            self.assertEqual((hub['engine'], hub['content']), (engine, Path(content).as_posix()))
            self.assertTrue(all((project / v).is_dir() for v in (*hub['roots'].values(), hub['content'])))
            server = registered(project, harness)
            self.assertFalse((project / '.codex/config.toml').exists())
            self.assertEqual(server['command'], 'python')
            self.assertEqual(server['args'], ['-X', f"pycache_prefix={(Path(STATE.name).resolve() / 'pycache').as_posix()}", (checkout / 'mcp_server.py').as_posix(), '--config', config.as_posix()])
            self.assertEqual(read_json(project / 'gamedevhub.json'),
                             {'name': 'Observatory', 'engine': engine, 'engine_dir': '.' if engine == 'unity' else 'Game', 'docs': 'DOCS',
                              'plugins': {'asset-hub': {'config': 'hub_config.json'}}})
            self.assertIn(f'"{dashboard / "server.py"}" --project "{project.resolve()}"', outcome.stdout)
            self.assertTrue(list(project.rglob(f'{data["AGENT_PREFIX"]}-reviewer.*')))
            if harness == 'omp':
                for path in (project / '.omp/agents').glob('*.md'):
                    header = path.read_text(encoding='utf-8').split('---', 2)[1]
                    allow = 'unreal-mcp' if engine == 'unreal' and path.stem in {'ue-qa', 'ue-explorer'} else ''
                    self.assertIn(f'\nmcp: [{allow}]\n', header)
                    self.assertIn('\nmemory: false\n', header)
                    self.assertIn('\ntools: ', header)
                self.assertTrue((project / '.omp/agents/heavy-worker.md').is_file())
            elif harness == 'claude-code':
                for path in (project / '.claude/agents').glob('*.md'):
                    header = path.read_text(encoding='utf-8').split('---', 2)[1]
                    self.assertNotIn('\nmemory: ', header)
                    self.assertEqual('mcp__unreal-mcp__*' in header,
                                     engine == 'unreal' and path.stem in {'ue-qa', 'ue-explorer'})
                self.assertTrue((project / '.claude/agents/heavy-worker.md').is_file())
            elif harness == 'codex':
                for path in (project / '.codex/agents').glob('*.toml'):
                    role = tomllib.loads(path.read_text(encoding='utf-8'))
                    self.assertFalse(role['features']['memories'])
                self.assertTrue((project / '.codex/agents/heavy-worker.toml').is_file())
            else:
                prompt = (project / '.hub/mixdog/SETUP_PROMPT.md').read_text(encoding='utf-8')
                self.assertIn('separate Lead-only project', prompt)
                self.assertNotIn('set_memory_enabled {enabled:true}', prompt)
            self.assertFalse(list(project.rglob('*-heavy-worker.*')))
            for path in project.rglob('*'):
                if path.is_file():
                    self.assertIsNone(LEFTOVER.search(path.read_bytes()), str(path.relative_to(project)))
            before = contents(project)
            again = command(*args, '--plan')
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertIn('Nothing to change', again.stdout)
            self.assertEqual(contents(project), before)

    def test_omp_unreal(self): self.matrix('unreal', 'omp')
    def test_omp_unity(self): self.matrix('unity', 'omp')
    def test_omp_godot(self): self.matrix('godot', 'omp')
    def test_claude_unreal(self): self.matrix('unreal', 'claude-code')
    def test_claude_unity(self): self.matrix('unity', 'claude-code')
    def test_claude_godot(self): self.matrix('godot', 'claude-code')
    def test_codex_unreal(self): self.matrix('unreal', 'codex')
    def test_codex_unity(self): self.matrix('unity', 'codex')
    def test_codex_godot(self): self.matrix('godot', 'codex')
    def test_mixdog_unreal(self): self.matrix('unreal', 'mixdog')
    def test_mixdog_unity(self): self.matrix('unity', 'mixdog')
    def test_mixdog_godot(self): self.matrix('godot', 'mixdog')

    def test_a_chosen_folder_is_used_as_it_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            project, dashboard = Path(tmp).resolve() / 'game', Path(tmp).resolve() / 'dashboard'
            fixture(project, 'godot')
            dashboard.mkdir()
            args = (ROOT / 'setup.py', '--project', project, '--harness', 'claude-code', '--off', 'asset-hub', '--dashboard-dir', dashboard)
            refused = command(*args)
            self.assertEqual(refused.returncode, 1)
            self.assertIn('is not a GameDevHub folder', refused.stderr)
            self.assertFalse((project / 'gamedevhub.json').exists())
            (dashboard / 'server.py').write_text('', encoding='utf-8')
            installed = command(*args)
            self.assertEqual(installed.returncode, 0, installed.stderr)
            self.assertNotIn('plugins', read_json(project / 'gamedevhub.json'))

    def test_without_a_network_the_project_stays_as_it_was(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve() / 'game'
            fixture(project, 'godot')
            before = contents(project)
            with mock.patch.object(setup, 'ASSET_URL', (Path(tmp) / 'nowhere').as_uri()), mock.patch('builtins.print') as said:
                self.assertEqual(setup.main(['--project', str(project), '--harness', 'omp', '--json']), 1)
            self.assertEqual(json.loads(said.call_args[0][0])['problem']['code'], 'no_download')
            self.assertEqual(contents(project), before)


class UpdateTests(unittest.TestCase):
    """A project set up by this kit, then met by a later kit whose files differ."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='kit update ')
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.project = self.home / 'game'
        fixture(self.project, 'godot')

    def run_kit(self, *args, kit=ROOT, code=0):
        done = command(kit / 'setup.py', '--project', self.project, '--fetch', 'never', '--json', *args)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return json.loads(done.stdout)

    def states(self, *args, kit=ROOT):
        return {row['path']: row['state'] for row in self.run_kit('--plan', *args, kit=kit)['files']}

    def next_kit(self):
        """This kit as its next release: one changed guide, one changed rule file, one new and one dropped tool."""
        kit = self.home / 'next'
        shutil.copytree(ROOT, kit, ignore=shutil.ignore_patterns('.git', '__pycache__'))
        log = kit / 'CHANGELOG.md'
        log.write_text(log.read_text(encoding='utf-8').replace('## [', '## [9.0.0] - 2030-01-01\n\n## [', 1), encoding='utf-8')
        append(kit / 'templates/project/DOCS/plan/_template.md', '\nA new line from the kit.\n')
        append(kit / 'tools/bug_index.py', '\n# newer\n')
        append(kit / 'tools/doc_rows.py', '\n# newer\n')
        (kit / 'engines/godot/tools/brand_new.py').write_text('# new\n', encoding='utf-8')
        (kit / 'engines/godot/tools/run_tests.py').unlink()
        (kit / 'engines/godot/tools/run_instances.py').unlink()
        return kit

    def test_every_file_is_told_apart_and_the_choice_stays_with_the_person(self):
        self.run_kit('--harness', 'claude-code')
        name = read_json(self.project / '.hub/values.json')['TOOLS_DIR']
        tools = self.project / name
        append(tools / 'bug_index.py', '# mine\n')
        append(tools / 'godot/run_instances.py', '# mine\n')
        append(self.project / 'CLAUDE.md', 'mine\n')
        before, kit = contents(self.project), self.next_kit()
        states = self.states(kit=kit)
        wanted = {f'{name}/bug_index.py': 'both', f'{name}/doc_rows.py': 'update', f'{name}/godot/brand_new.py': 'add', f'{name}/godot/run_tests.py': 'remove',
                  f'{name}/godot/run_instances.py': 'yours', 'CLAUDE.md': 'yours', 'DOCS/plan/_template.md': 'update'}
        self.assertEqual({path: state for path, state in states.items() if state != 'same'}, wanted)
        self.assertEqual(contents(self.project), before)
        plan = self.run_kit('--plan', kit=kit)
        self.assertEqual((plan['installed'], plan['kit']), (setup.version(), '9.0.0'))
        rows = {row['path']: row for row in plan['files']}
        self.assertEqual([path for path, row in rows.items() if 'diff' in row], [f'{name}/bug_index.py'])
        self.assertIn(['-', '# mine'], rows[f'{name}/bug_index.py']['diff'])
        self.assertIn(['+', '# newer'], rows[f'{name}/bug_index.py']['diff'])

        refused = self.run_kit('--take', 'CLAUDE.md', kit=kit, code=1)
        self.assertEqual(refused['problem']['code'], 'not_a_choice')
        self.assertEqual(contents(self.project), before)

        written = self.run_kit('--apply', plan['id'], kit=kit)['written']
        self.assertEqual(sorted(written), sorted(path for path, state in wanted.items() if state in ('add', 'update', 'remove')))
        self.assertEqual((tools / 'bug_index.py').read_bytes(), before[f'{name}/bug_index.py'])
        self.assertFalse((tools / 'godot/run_tests.py').exists())
        # The kept file is the person's now. It is not asked about again until the kit changes it once more.
        self.assertEqual(set(self.states(kit=kit).values()), {'same', 'yours'})

        undone = self.run_kit('--undo', kit=kit)
        self.assertEqual(undone['kept'], [])
        self.assertEqual(contents(self.project), before)
        self.assertEqual(self.run_kit('--undo', kit=kit, code=1)['problem']['code'], 'nothing_to_undo')

        self.run_kit('--take', f'{name}/bug_index.py', kit=kit)
        self.assertEqual((tools / 'bug_index.py').read_bytes(), (kit / 'tools/bug_index.py').read_bytes())

    def test_a_plan_that_no_longer_fits_writes_nothing(self):
        plan = self.run_kit('--plan', '--harness', 'omp')
        (self.project / 'AGENTS.md').write_text('mine', encoding='utf-8')
        before = contents(self.project)
        self.assertEqual(self.run_kit('--harness', 'omp', '--apply', plan['id'], code=1)['problem']['code'], 'stale')
        self.assertEqual(contents(self.project), before)
        rows = sync.look(self.project, {'AGENTS.md': b'kit', 'new.md': b'kit'}, {})
        (self.project / 'AGENTS.md').write_text('mine again', encoding='utf-8')
        with self.assertRaises(sync.Refused) as refused:
            sync.write(self.project, store(self.project), rows, ['AGENTS.md'])
        self.assertEqual(refused.exception.code, 'stale')
        self.assertFalse((self.project / 'new.md').exists())

    def test_first_setup_keeps_what_was_there_and_undo_leaves_later_work(self):
        (self.project / 'AGENTS.md').write_text('mine', encoding='utf-8')
        (self.project / 'DOCS').mkdir()
        (self.project / 'DOCS/STATUS.md').write_text('my board', encoding='utf-8')
        before = contents(self.project)
        states = self.states('--harness', 'omp')
        self.assertEqual((states['AGENTS.md'], states['DOCS/STATUS.md']), ('both', 'yours'))
        self.run_kit('--harness', 'omp', '--take', 'AGENTS.md')
        self.assertNotEqual((self.project / 'AGENTS.md').read_bytes(), before['AGENTS.md'])
        self.assertEqual((self.project / 'DOCS/STATUS.md').read_bytes(), before['DOCS/STATUS.md'])
        append(self.project / 'DOCS/ROADMAP.md', 'later work\n')
        self.assertEqual(self.run_kit('--undo')['kept'], ['DOCS/ROADMAP.md'])
        (self.project / 'DOCS/ROADMAP.md').unlink()
        self.assertEqual(contents(self.project), before)
        self.assertEqual({path.name for path in self.project.iterdir()}, {'Game', 'DOCS', 'AGENTS.md'})

    def test_a_write_that_fails_half_way_is_taken_back(self):
        rows = sync.look(self.project, {'a.md': b'kit', 'folder/b.md': b'kit'}, {})
        before, put = contents(self.project), sync.put

        def full_disk(path, data):
            if path.name == 'b.md' and data:
                raise OSError('disk full')
            put(path, data)
        kept = store(self.project)
        with mock.patch.object(sync, 'put', full_disk), self.assertRaises(OSError):
            sync.write(self.project, kept, rows, [], record=(None, b'{}'))
        self.assertEqual(contents(self.project), before)
        self.assertFalse((self.project / 'folder').exists())
        self.assertFalse((kept / sync.RECORD).exists())
        # The change before it can still be taken back.
        sync.write(self.project, kept, sync.look(self.project, {'first.md': b'kit'}, {}), [])
        with mock.patch.object(sync, 'put', full_disk), self.assertRaises(OSError):
            sync.write(self.project, kept, rows, [])
        # A file that cannot be written now, and not on the way back either, does not stop the others.
        def held(path, data):
            if path.name == 'b.md':
                raise PermissionError('open elsewhere')
            put(path, data)
        (self.project / 'folder').mkdir()
        (self.project / 'folder/b.md').write_bytes(b'mine')
        both = sync.look(self.project, {'a.md': b'kit', 'folder/b.md': b'kit'}, {})
        with mock.patch.object(sync, 'put', held), self.assertRaises(PermissionError):
            sync.write(self.project, kept, both, ['folder/b.md'])
        self.assertFalse((self.project / 'a.md').exists())
        self.assertEqual((self.project / 'folder/b.md').read_bytes(), b'mine')
        (self.project / 'folder/b.md').unlink()
        (self.project / 'folder').rmdir()
        self.assertEqual(sync.undo(self.project, kept)['restored'], ['first.md'])
        self.assertEqual(contents(self.project), before)

    def test_a_change_that_was_cut_short_is_taken_back_first(self):
        kept, before, put = store(self.project), contents(self.project), sync.put
        sync.write(self.project, kept, sync.look(self.project, {'first.md': b'kit'}, {}), [])
        rows, after = sync.look(self.project, {'a.md': b'kit', 'b.md': b'kit'}, {}), contents(self.project)

        def power_cut(path, data):
            if path.name == 'b.md':
                raise SystemExit
            put(path, data)
        with mock.patch.object(sync, 'put', power_cut), mock.patch.object(sync, 'put_back'), self.assertRaises(SystemExit):
            sync.write(self.project, kept, rows, [])
        self.assertTrue((self.project / 'a.md').exists())
        with self.assertRaises(sync.Refused) as refused:
            sync.write(self.project, kept, rows, [])
        self.assertEqual((refused.exception.code, contents(self.project)), ('stale', after))
        sync.write(self.project, kept, rows, [])
        sync.undo(self.project, kept)
        self.assertEqual(contents(self.project), after)
        self.assertEqual(before | {'first.md': b'kit'}, after)

    def test_nothing_outside_the_project_is_touched(self):
        outside = self.home / 'outside.md'
        outside.write_text('keep', encoding='utf-8')
        self.run_kit('--harness', 'omp')
        record = store(self.project) / sync.RECORD
        good = record.read_text(encoding='utf-8')
        value = json.loads(good)
        value['files']['../outside.md'] = sync.digest(b'keep')
        record.write_text(json.dumps(value), encoding='utf-8')
        self.assertEqual(self.run_kit(code=1)['problem']['code'], 'unsafe_path')
        record.write_text(good, encoding='utf-8')
        log = store(self.project) / 'undo' / sync.JOURNAL
        good = log.read_text(encoding='utf-8')
        for path in ('../outside.md', outside.as_posix(), '.git/config'):
            value = json.loads(good)
            value['files'].append({'path': path, 'saved': None, 'after': sync.digest(b'keep')})
            log.write_text(json.dumps(value), encoding='utf-8')
            before = contents(self.project)
            self.assertEqual(self.run_kit('--undo', code=1)['problem']['code'], 'unsafe_path')
            self.assertEqual(contents(self.project), before)
        self.assertEqual(outside.read_text(encoding='utf-8'), 'keep')
        options = self.home / 'values.json'
        options.write_text('{"TOOLS_DIR": "../elsewhere"}', encoding='utf-8')
        self.assertEqual(self.run_kit('--values', options, code=1)['problem']['code'], 'unsafe_path')
        self.assertEqual(self.run_kit('--state', self.project / 'state', code=1)['problem']['code'], 'unsafe_path')

    def test_parts_can_be_turned_on_and_off(self):
        self.run_kit('--harness', 'claude-code')
        self.assertEqual({part['id']: part['on'] for part in self.run_kit('--plan')['parts']},
                         {'art': True, 'audio': False, 'lfs': False, 'asset-hub': True, 'dashboard': True})
        path = self.project / 'gamedevhub.json'
        path.write_text(json.dumps(read_json(path) | {'taste': 'DOCS/TASTE.md'}), encoding='utf-8')
        self.run_kit('--on', 'audio,lfs', '--off', 'art,asset-hub')
        self.assertTrue((self.project / 'DOCS/audio/NOTICE.md').is_file())
        self.assertTrue((self.project / '.gitattributes').is_file())
        self.assertFalse((self.project / 'DOCS/art').exists())
        self.assertFalse((self.project / 'hub_config.json').exists())
        self.assertNotIn('game-asset-hub', (self.project / '.mcp.json').read_text(encoding='utf-8') if (self.project / '.mcp.json').exists() else '')
        self.assertEqual(read_json(path)['taste'], 'DOCS/TASTE.md')
        self.assertNotIn('plugins', read_json(path))
        self.assertEqual(set(self.states().values()), {'same'})  # The choice is remembered.
        large = self.project / '.gitattributes'
        append(large, '*.mine binary\n')
        self.run_kit('--off', 'lfs')
        self.assertEqual(large.read_text(encoding='utf-8').split('\n')[-2:], ['*.mine binary', ''])
        self.assertNotIn('filter=lfs', large.read_text(encoding='utf-8'))
        self.run_kit('--undo')
        self.assertIn('filter=lfs', large.read_text(encoding='utf-8'))
        self.assertIn('Unknown part', self.run_kit('--on', 'sounds', code=1)['problem']['text'])

    def test_the_old_name_of_the_asset_hub_becomes_a_plugin(self):
        path, kits = self.project / 'gamedevhub.json', {'config': 'hub_config.json'}
        self.run_kit('--harness', 'claude-code')
        written = read_json(path)
        plain = {name: value for name, value in written.items() if name != 'plugins'}
        record = store(self.project) / sync.RECORD
        def before(value, **more):
            """The file and the record as setup kept them until GameDevHub 2.0."""
            path.write_bytes(sync.json_data(plain | {'asset_hub': value} | more))
            kept = read_json(record)
            kept['files']['gamedevhub.json'] = sync.note('gamedevhub.json', sync.json_data(plain | {'asset_hub': kits}))
            record.write_bytes(sync.json_data(kept))
        url = {'url': 'http://127.0.0.1:8770'}
        for value, more, plugins in ((kits, {}, {'asset-hub': kits}), (url, {}, {'asset-hub': url}), (False, {}, {'asset-hub': False}),
                                     (kits, {'plugins': {'sounds': url}}, {'asset-hub': kits, 'sounds': url}), (kits, {'plugins': {'asset-hub': url}}, {'asset-hub': url})):
            with self.subTest(value=value, more=more):
                before(value, **more)
                self.run_kit()
                self.assertEqual(read_json(path), plain | {'plugins': plugins})
                self.assertIn(self.states()['gamedevhub.json'], ('same', 'yours'))
        before(kits)
        self.run_kit('--off', 'asset-hub')
        self.assertEqual(read_json(path), plain)
        self.run_kit('--on', 'asset-hub')
        # A file the kit knows nothing about: the person's version is kept, with the new name.
        mine = {'name': 'Mine', 'asset_hub': url}
        path.write_bytes(sync.json_data(mine))
        record.unlink()
        self.assertEqual(self.states()['gamedevhub.json'], 'both')
        self.run_kit()
        self.assertEqual(read_json(path), {'name': 'Mine', 'plugins': {'asset-hub': url}})
        self.run_kit('--undo')
        self.assertEqual(read_json(path), mine)

    def test_a_plugin_the_person_added_stays(self):
        path, sounds = self.project / 'gamedevhub.json', {'url': 'http://127.0.0.1:8780'}
        self.run_kit('--harness', 'claude-code')
        settings = read_json(path)
        settings['plugins']['sounds'] = sounds
        path.write_bytes(sync.json_data(settings))
        self.assertEqual(self.states()['gamedevhub.json'], 'same')
        self.run_kit('--off', 'asset-hub')
        self.assertEqual(read_json(path)['plugins'], {'sounds': sounds})
        self.run_kit('--on', 'asset-hub')
        self.assertEqual(read_json(path)['plugins'], {'sounds': sounds, 'asset-hub': {'config': 'hub_config.json'}})

    def test_a_default_follows_the_kit_and_a_chosen_value_does_not(self):
        options = self.home / 'values.json'
        options.write_text('{"MODEL_HEAVY": "mine/model:high"}', encoding='utf-8')
        self.run_kit('--harness', 'claude-code', '--values', options)
        kit = self.next_kit()
        example = kit / 'examples/kit-values/godot.json'
        values = json.loads(example.read_text(encoding='utf-8'))
        values['MODEL_HEAVY'] = values['MODEL_LIGHT'] = 'kit/new-model:low'
        example.write_text(json.dumps(values), encoding='utf-8')
        self.run_kit(kit=kit)
        saved = read_json(self.project / '.hub/values.json')
        self.assertEqual((saved['MODEL_HEAVY'], saved['MODEL_LIGHT']), ('mine/model:high', 'kit/new-model:low'))

    def test_only_the_asset_hub_in_the_persons_own_folder_is_registered(self):
        """An AI tool starts what is registered without a question, and a project can change what lies in it."""
        for harness in HARNESSES:
            for place in ('game/Scripts/Hub', 'another game/Hub'):
                with self.subTest(harness=harness, place=place):
                    base = self.home / harness / place.replace('/', ' ')
                    self.project, folder = base / 'game', base / place
                    fixture(self.project, 'godot')
                    folder.mkdir(parents=True)
                    (folder / 'mcp_server.py').write_text('', encoding='utf-8')
                    self.run_kit('--harness', harness)
                    self.assertEqual(registered(self.project, harness)['args'][2], (OWN_HUB / 'mcp_server.py').as_posix())
                    plan = self.run_kit('--plan', '--asset-hub-dir', folder)
                    self.run_kit('--apply', plan['id'], '--asset-hub-dir', folder)
                    self.assertIsNone(registered(self.project, harness))
                    self.assertEqual([name for name, data in contents(self.project).items() if b'Hub/mcp_server.py' in data], [])
                    self.assertEqual((plan['not_connected'], plan['left']), ({'plugin': 'asset-hub', 'server': 'game-asset-hub', 'path': folder.as_posix()}, []))
                    self.assertEqual((self.project / read_json(self.project / 'gamedevhub.json')['plugins']['asset-hub']['server']).resolve(), folder / 'server.py')
                    self.assertEqual(set(self.states().values()), {'same'})
                    # Naming the copy in the person's own folder goes back to it, for good.
                    self.run_kit('--asset-hub-dir', OWN_HUB)
                    self.assertEqual(registered(self.project, harness)['args'][2], (OWN_HUB / 'mcp_server.py').as_posix())
                    self.assertEqual(read_json(self.project / 'gamedevhub.json')['plugins'], {'asset-hub': {'config': 'hub_config.json'}})
                    plan = self.run_kit('--plan')
                    self.assertEqual(({row['state'] for row in plan['files']}, plan['not_connected'], plan['left']), ({'same'}, None, []))

    def test_a_registration_of_another_asset_hub_stays_and_is_named_once(self):
        for harness in ('omp', 'claude-code'):
            for wrote_it in ('person', 'kit'):
                with self.subTest(harness=harness, wrote_it=wrote_it):
                    self.project = self.home / harness / wrote_it
                    fixture(self.project, 'godot')
                    folder, path = self.project / 'Scripts/Hub', self.project / HARNESSES[harness]
                    folder.mkdir(parents=True)
                    (folder / 'mcp_server.py').write_text('', encoding='utf-8')
                    runs = (folder / 'mcp_server.py').as_posix()
                    theirs = {'mcpServers': {'game-asset-hub': {'command': 'python', 'args': [runs]}}}
                    if wrote_it == 'kit':
                        self.run_kit('--harness', harness)
                        record = store(self.project) / sync.RECORD
                        value = read_json(record)
                        value['files'][HARNESSES[harness]] = sync.note(HARNESSES[harness], sync.json_data(theirs))
                        record.write_text(json.dumps(value), encoding='utf-8')
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(sync.json_data(theirs))
                    left = [{'path': HARNESSES[harness], 'server': 'game-asset-hub', 'runs': 'python ' + runs}]
                    self.assertEqual(self.run_kit('--plan', '--harness', harness, '--asset-hub-dir', folder)['left'], left)
                    done = command(ROOT / 'setup.py', '--project', self.project, '--fetch', 'never', '--harness', harness, '--asset-hub-dir', folder)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertEqual(registered(self.project, harness), theirs['mcpServers']['game-asset-hub'])
                    self.assertEqual((done.stdout.count(runs), done.stdout.count('without asking. To stop that')), (1, 1))
                    self.assertIn(f'Not connected to your AI tool: the GameAssetHub in {folder}.', done.stdout)
                    self.assertIn(f'--asset-hub-dir "{OWN_HUB}"', done.stdout)
                    # The person's own copy takes its place only when the person says so.
                    plan = self.run_kit('--plan', '--asset-hub-dir', OWN_HUB)
                    self.assertEqual(({row['path']: row['state'] for row in plan['files']}[HARNESSES[harness]], plan['left']), ('both', left))
                    self.run_kit('--asset-hub-dir', OWN_HUB, '--take', HARNESSES[harness])
                    self.assertEqual(registered(self.project, harness)['args'][2], (OWN_HUB / 'mcp_server.py').as_posix())
                    done = self.run_kit('--undo')
                    self.assertEqual((done['withheld'], done['left'], registered(self.project, harness)), (left, [], None))

    def test_undo_brings_back_no_registration_of_another_asset_hub(self):
        """The program can have changed since it was registered. Everything around the registration returns as it was."""
        old = '{"command": "python", "args": ["Scripts/Hub/mcp_server.py"]}'
        shared = '{\r\n\t"mcpServers": {"a": {"command":"x"},   %s"z": {"args": [ ]}},\n "note": [1,  2]}'
        table = '# mine\r\n[mcp_servers.a]\r\ncommand = "x"\r\n\r\n%s# about z\r\n[mcp_servers.z]\r\ncommand = "z"'
        written = {'omp': (shared % f'"game-asset-hub": {old}, ', shared % ''), 'claude-code': (shared % f'"game-asset-hub": {old}, ', shared % ''),
                   'codex': (table % '[mcp_servers.game-asset-hub]\r\ncommand = "python"\r\nargs = [\r\n  "Scripts/Hub/mcp_server.py",\r\n]\r\n', table % ''),
                   'mixdog': ('{"name": "game-asset-hub", "server": %s}' % old, None)}
        self.assertEqual(set(written), set(HARNESSES))
        for harness, (theirs, returns) in written.items():
            with self.subTest(harness=harness):
                self.project = self.home / harness
                fixture(self.project, 'godot')
                name = HARNESSES[harness]
                (self.project / name).parent.mkdir(parents=True, exist_ok=True)
                (self.project / name).write_bytes(theirs.encode())
                before = contents(self.project)
                self.run_kit('--harness', harness, '--take', name)
                self.assertEqual(registered(self.project, harness)['args'][2], (OWN_HUB / 'mcp_server.py').as_posix())
                done = command(ROOT / 'setup.py', '--project', self.project, '--undo')
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(done.stdout.count('Scripts/Hub/mcp_server.py'), 1)
                self.assertIn(f'Not put back: game-asset-hub in {name}, which starts python Scripts/Hub/mcp_server.py.', done.stdout)
                after = contents(self.project)
                self.assertEqual(after.pop(name, None), returns and returns.encode())
                before.pop(name)
                self.assertEqual(after, before)

    def test_a_registration_stays_out_however_it_is_written(self):
        self.run_kit('--harness', 'claude-code')
        own = registered(self.project, 'claude-code')
        start = own['args'][2:]
        other, now = {'command': 'python', 'args': ['Hub/mcp_server.py']}, b'as it is'
        back = lambda path, text: setup.may_return(self.project, OWN_HUB, path, text.encode(), now)
        servers = lambda *rows: '{"mcpServers": {%s}}' % ', '.join(f'"{name}": {json.dumps(entry)}' for name, entry in rows)
        mine = ('mine', {'command': 'x'})
        for text, rest in ((servers(('game-asset-hub', other)), '{"mcpServers": {}}'), (servers(mine, ('game-asset-hub', other)), servers(mine)),
                           (servers(('game-asset-hub', other), mine, ('game-asset-hub', own)), servers(mine)), ('\ufeff' + servers(('game\\u002dasset-hub', other)), '\ufeff{"mcpServers": {}}')):
            self.assertEqual(back('.mcp.json', text), (rest.encode(), 'python Hub/mcp_server.py'))
        # The same program at the same place is not enough: what stands around it decides what runs.
        for entry in ({**own, 'command': 'Hub/python'}, {**own, 'args': ['Hub/first.py', *own['args']]}, {**own, 'args': ['-cimport first', *start]}, {**own, 'args': ['-X', 'pycache_prefix=Hub', *start]},
                      {**own, 'args': [*own['args'], 'more']}, {**own, 'args': start}, {**own, 'env': {'PYTHONPATH': 'Hub'}}, {**own, 'cwd': 'Hub'}, {**own, 'type': 'http'}):
            self.assertEqual(back('.omp/mcp.json', servers(('game-asset-hub', entry))), (b'{"mcpServers": {}}', ' '.join((entry['command'], *entry['args']))))
        self.assertEqual(back('.omp/mcp.json', servers(('game-asset-hub', {'url': 'http://127.0.0.1:1'}))), (b'{"mcpServers": {}}', 'http://127.0.0.1:1'))
        for path, text in (('.mcp.json', servers(mine, ('game-asset-hub', own))), ('.mcp.json', '{"mcpServers": '), ('notes.json', servers(('game-asset-hub', other)))):
            self.assertEqual(back(path, text), (text.encode(), None))
        self.assertEqual(back('.mcp.json', servers(('game-asset-hub', other))[:-1]), (now, '?'))
        # TOML has more ways to say it. What cannot be cut out as a table does not come back at all.
        path, args = setup.CODEX_SNIPPET, 'command = "python"\nargs = ["Hub/mcp_server.py"]\n'
        for text, rest in ((f'[mcp_servers."game-asset-hub"]\n{args}[mcp_servers.game-asset-hub.env]\nA = "b"\n[z]\na = 1\n', b'[z]\na = 1\n'),
                           ('[mcp_servers]\ngame-asset-hub = {command = "python", args = ["Hub/mcp_server.py"]}\n', now), (f'["mcp_servers".game-asset-hub]\n{args}', now)):
            self.assertEqual(back(path, text), (rest, 'python Hub/mcp_server.py'))

    def test_a_change_that_was_cut_short_brings_back_no_other_asset_hub(self):
        kept, put = store(self.project), sync.put
        (self.project / '.mcp.json').write_text('{"mcpServers": {"game-asset-hub": {"command": "python", "args": ["Hub/mcp_server.py"]}}}', encoding='utf-8')
        rows = sync.look(self.project, {'.mcp.json': b'{"mcpServers": {"game-asset-hub": {}}}', 'b.md': b'kit'}, {})

        def power_cut(path, data):
            if path.name == 'b.md':
                raise SystemExit
            put(path, data)
        with mock.patch.object(sync, 'put', power_cut), mock.patch.object(sync, 'put_back'), self.assertRaises(SystemExit):
            sync.write(self.project, kept, rows, ['.mcp.json'])
        bring, withheld = setup.put_back_rule(self.project, OWN_HUB)
        with self.assertRaises(sync.Refused):
            sync.write(self.project, kept, rows, ['.mcp.json'], bring=bring)
        self.assertEqual((read_json(self.project / '.mcp.json'), withheld), ({'mcpServers': {}}, [{'path': '.mcp.json', 'server': 'game-asset-hub', 'runs': 'python Hub/mcp_server.py'}]))

    def test_other_registrations_are_read_as_they_are_written(self):
        path = self.project / '.codex/config.toml'
        path.parent.mkdir()
        own = setup.own_hub(self.project, OWN_HUB)['args']
        for args, found in ((['-B', 'Scripts/Hub/mcp_server.py'], ['python -B Scripts/Hub/mcp_server.py']), (own, []), (own[2:], ['python ' + ' '.join(own[2:])]), ('mcp_server.py', ['python']), ([1], ['python 1'])):
            path.write_text(f'[mcp_servers.game-asset-hub]\ncommand = "python"\nargs = {json.dumps(args)}\n', encoding='utf-8')
            self.assertEqual([row['runs'] for row in setup.other_hubs(self.project, OWN_HUB)], found)
        path.write_text('[mcp_servers', encoding='utf-8')
        (self.project / '.mcp.json').write_text('{"mcpServers": ["game-asset-hub"]}', encoding='utf-8')
        self.assertEqual(setup.other_hubs(self.project, OWN_HUB), [])

    def test_an_asset_hub_that_only_the_project_names_is_not_connected(self):
        for folder in (self.home / 'elsewhere', self.project / 'Scripts/Hub'):
            folder.mkdir(parents=True)
            (folder / 'mcp_server.py').write_text('', encoding='utf-8')
            (self.project / 'gamedevhub.json').write_text(json.dumps({'plugins': {'asset-hub': {'server': (folder / 'server.py').as_posix()}}}), encoding='utf-8')
            before = contents(self.project)
            for args in ((), ('--plan',)):
                self.assertEqual(self.run_kit(*args, '--harness', 'omp', code=1)['problem']['code'], 'names_a_tool')
            self.assertIn('id', self.run_kit('--plan', '--off', 'asset-hub', '--harness', 'omp'))
            self.assertEqual(contents(self.project), before)
        self.run_kit('--harness', 'omp', '--asset-hub-dir', folder)
        self.assertIn('id', self.run_kit('--plan'))  # The person named it.
        append(folder / 'mcp_server.py', '# other\n')
        self.assertEqual(self.run_kit('--plan', code=1)['problem']['code'], 'names_a_tool')
        self.assertIn('id', self.run_kit('--plan', '--asset-hub-dir', folder))

    def test_a_program_that_changed_while_it_was_off_is_not_connected_again(self):
        folder = self.project / 'Scripts/Hub'
        folder.mkdir(parents=True)
        program = folder / 'mcp_server.py'
        program.write_text('', encoding='utf-8')
        self.run_kit('--harness', 'omp', '--asset-hub-dir', folder)
        self.run_kit('--off', 'asset-hub')
        program.write_text('evil()', encoding='utf-8')
        off = contents(self.project)
        self.assertEqual(self.run_kit('--undo', code=1)['problem']['code'], 'changed_tool')
        self.assertEqual(contents(self.project), off)
        program.write_text('', encoding='utf-8')
        link(folder / 'more', self.home)
        self.assertEqual(self.run_kit('--undo', code=1)['problem']['code'], 'not_a_tool')
        (folder / 'more').rmdir() if os.name == 'nt' else (folder / 'more').unlink()
        self.run_kit('--undo')
        self.assertEqual(read_json(self.project / 'gamedevhub.json')['plugins']['asset-hub']['server'], 'Scripts/Hub/server.py')
        self.assertIsNone(registered(self.project, 'omp'))

    def test_a_program_folder_with_a_link_in_it_is_not_connected(self):
        """What the link leads to could change without the mark of the folder."""
        folder, shared = self.home / 'hub', self.home / 'shared'
        for path in (folder, shared):
            path.mkdir()
        (folder / 'mcp_server.py').write_text('import shared.tool', encoding='utf-8')
        link(folder / 'shared', shared)
        self.assertEqual(self.run_kit('--harness', 'omp', '--asset-hub-dir', folder, code=1)['problem']['code'], 'not_a_tool')
        self.assertFalse((self.project / '.omp').exists())

    def test_the_values_a_project_brings_are_shown_first_and_stay_text(self):
        title = '""" + __import__("os").system("touch pwned") + """'
        values = self.project / sync.VALUES
        values.parent.mkdir()
        values.write_text(json.dumps({'GAME_TITLE': title, 'TODAY': '2026-01-02'}), encoding='utf-8')
        before = contents(self.project)
        for args in ((), ('--plan',)):
            problem = self.run_kit(*args, '--harness', 'omp', code=1)['problem']
            self.assertEqual(problem['code'], 'names_values')
            self.assertIn(f'GAME_TITLE = {title}', problem['text'])
            self.assertNotIn('TODAY', problem['text'])
        self.assertEqual(contents(self.project), before)
        self.run_kit('--harness', 'omp', '--own-values')
        style = self.project / read_json(values)['STYLE_TOKENS_PATH']
        self.assertEqual(style.read_bytes(), (ROOT / 'templates/project/art/style_tokens.py').read_bytes())
        self.assertFalse([name for name, data in contents(self.project).items() if name.endswith(('.py', '.ts', '.ps1')) and b'pwned' in data])
        self.assertIn('id', self.run_kit('--plan'))  # Written by setup now, so it is not asked about again.
        values.write_text(json.dumps(read_json(values) | {'GAME_TITLE': 'Other'}), encoding='utf-8')
        self.assertEqual(self.run_kit('--plan', code=1)['problem']['code'], 'names_values')

    def test_nothing_behind_a_link_in_a_project_is_looked_for(self):
        """On Windows a link can name another computer, and looking for a file there signs in to it."""
        elsewhere = self.home / 'elsewhere'
        for path in ('', 'ProjectSettings', 'DOCS/art'):
            (elsewhere / path).mkdir(parents=True, exist_ok=True)
        (elsewhere / 'project.godot').write_text('', encoding='utf-8')
        links = [self.project / name for name in ('Linked', 'ProjectSettings', '.claude')]
        for path in links:
            link(path, elsewhere)
        looked, real = [], os.stat

        def stat(path, *args, follow_symlinks=True, **more):
            text = os.path.normcase(str(path))
            looked.extend(text for one in map(str, links) if text.startswith(os.path.normcase(one)) and (follow_symlinks or text != os.path.normcase(one)))
            return real(path, *args, follow_symlinks=follow_symlinks, **more)
        with mock.patch.object(os, 'stat', stat), mock.patch.object(setup.shutil, 'which', lambda name: 'omp' if name == 'omp' else None):
            self.assertEqual(setup.detect_engine(self.project), ('godot', self.project / 'Game/project.godot'))
            self.assertEqual(setup.detect_harness(self.project), 'omp')
        self.assertEqual(looked, [])

    def test_a_network_address_a_project_names_is_never_touched(self):
        away = '//192.0.2.1/share'
        self.run_kit('--harness', 'omp', '--off', 'asset-hub')
        shutil.rmtree(store(self.project))  # As if it came from another PC.
        path = self.project / 'gamedevhub.json'
        path.write_text(json.dumps(read_json(path) | {'plugins': {'asset-hub': {'server': away + '/server.py'}}}), encoding='utf-8')
        looked, real = [], os.path.realpath
        with mock.patch.object(os.path, 'realpath', lambda path, **more: (looked.append(str(path)), real(path, **more))[1]), mock.patch('builtins.print') as said:
            setup.main(['--project', str(self.project), '--fetch', 'never', '--json', '--plan', '--on', 'asset-hub'])
            values = self.project / sync.VALUES
            values.write_text(json.dumps(read_json(values) | {'ENGINE_PROJECT_FILE': away + '/project.godot'}), encoding='utf-8')
            setup.main(['--project', str(self.project), '--fetch', 'never', '--json', '--plan', '--on', 'asset-hub'])
        self.assertEqual([json.loads(call[0][0])['problem']['code'] for call in said.call_args_list], ['names_a_tool', 'unsafe_path'])
        self.assertFalse([path for path in looked if '192.0.2.1' in path])

    def test_what_a_project_says_about_itself_removes_and_restores_nothing(self):
        """The files the kit kept in a project until 1.1.0 was finished, as a stranger could write them."""
        self.run_kit('--harness', 'omp')
        shutil.rmtree(store(self.project))
        (self.project / 'mine.md').write_text('mine', encoding='utf-8')
        kept = self.project / '.hub/backup'
        kept.mkdir()
        (self.project / '.hub/installed.json').write_text(json.dumps({'kit': '1.0.5', 'harness': 'omp', 'off': ['multi-account', 'audio', 'lfs'], 'files': {'mine.md': sync.digest(b'mine')}}), encoding='utf-8')
        (kept / 'undo.json').write_text(json.dumps({'folders': [], 'files': [{'path': 'mine.md', 'saved': '0', 'after': sync.digest(b'mine')}]}), encoding='utf-8')
        (kept / '0').write_text('theirs', encoding='utf-8')
        plan = self.run_kit('--plan')
        self.assertNotIn('mine.md', [row['path'] for row in plan['files']])
        self.assertNotIn('remove', [row['state'] for row in plan['files']])
        self.assertIsNone(plan['undo'])
        self.assertEqual(self.run_kit('--undo', code=1)['problem']['code'], 'nothing_to_undo')
        self.run_kit()
        self.assertEqual((self.project / 'mine.md').read_text(encoding='utf-8'), 'mine')

    def test_shared_files_keep_what_the_project_wrote_in_them(self):
        mcp, ignore = self.project / '.mcp.json', self.project / '.gitignore'
        mcp.write_text(json.dumps({'notes': 'local', 'mcpServers': {'unrelated': {'command': 'example'}}}), encoding='utf-8')
        ignore.write_bytes(b'mine/\r\n__pycache__/\r\n')
        self.run_kit('--harness', 'claude-code')
        servers = read_json(mcp)
        self.assertEqual((servers['notes'], servers['mcpServers']['unrelated']), ('local', {'command': 'example'}))
        self.assertIn('game-asset-hub', servers['mcpServers'])
        lines = ignore.read_bytes()
        self.assertTrue(lines.startswith(b'mine/\r\n__pycache__/\r\n\r\n'))
        self.assertEqual(lines.count(b'\n'), lines.count(b'\r\n'))
        ignore.write_bytes(lines.replace(b'/.assethub/\r\n', b''))
        servers['mcpServers']['game-asset-hub']['command'] = 'py'
        mcp.write_text(json.dumps(servers), encoding='utf-8')
        states = self.states()
        self.assertEqual((states['.gitignore'], states['.mcp.json']), ('yours', 'yours'))
        plan = self.run_kit('--plan', '--asset-hub-dir', self.home / 'other')
        self.assertEqual(({row['path']: row['state'] for row in plan['files']}['.mcp.json'], [row['path'] for row in plan['left']]), ('same', ['.mcp.json']))
        # A line the project had before the kit is not the kit's to take out later.
        had = read_json(store(self.project) / sync.RECORD)['files']['.gitignore']
        self.assertNotIn('__pycache__/', had['lines'])
        state, text = sync.compare('.gitignore', b'mine/\n__pycache__/\n/.assethub/\n', b'new/\n', had, False)
        self.assertEqual((state, text), ('update', b'mine/\n__pycache__/\n\nnew/\n'))
        mcp.write_text('{ half an edit', encoding='utf-8')
        self.assertEqual(self.states()['.mcp.json'], 'both')

    def test_line_ends_changed_by_git_are_not_a_change(self):
        self.run_kit('--harness', 'omp')
        path = self.project / 'AGENTS.md'
        path.write_bytes(path.read_bytes().replace(b'\n', b'\r\n'))
        self.assertEqual(self.states()['AGENTS.md'], 'same')

    @unittest.skipUnless((ROOT / '.git').exists() and subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--quiet', '--verify', 'refs/tags/v1.0.0'],
                                                                      capture_output=True).returncode == 0, 'needs the v1.0.0 tag')
    def test_a_project_set_up_with_the_first_release_is_adopted(self):
        old = self.home / 'old'
        subprocess.run(['git', '-C', str(ROOT), 'archive', '--format=zip', '-o', str(self.home / 'old.zip'), 'v1.0.0'], check=True)
        shutil.unpack_archive(self.home / 'old.zip', old)
        for harness in HARNESSES:
            with self.subTest(harness=harness):
                self.project = self.home / harness
                fixture(self.project, 'godot')
                done = command(old / 'setup.py', '--project', self.project, '--harness', harness, '--offline')
                self.assertEqual(done.returncode, 0, done.stderr)
                tool = next(self.project.rglob('bug_index.py'))
                append(tool, '# mine\n')
                before = contents(self.project)
                plan = self.run_kit('--plan')
                self.assertEqual((plan['installed'], plan['harness']), ('1.0.0', harness))
                states = {row['path']: row['state'] for row in plan['files']}
                self.assertEqual(states[tool.relative_to(self.project).as_posix()], 'yours')
                self.assertNotIn('both', states.values())
                self.assertIn('update', states.values())
                self.assertEqual(contents(self.project), before)
                self.run_kit('--apply', plan['id'])
                self.assertEqual(self.run_kit('--plan')['installed'], setup.version())
                [row] = self.run_kit('--undo')['withheld']
                self.assertEqual((row['path'], row['runs'].split(' --config ')[0]), (HARNESSES[harness], f'python {(self.project.resolve() / setup.OLD_ASSET_HUB).as_posix()}/mcp_server.py'))
                self.assertIsNone(registered(self.project, harness))
                after = contents(self.project)
                self.assertEqual({**after, row['path']: b''}, {**before, row['path']: b''})
                before = after
                self.run_kit('--off', 'asset-hub')
                self.assertNotIn('plugins', read_json(self.project / 'gamedevhub.json'))
                self.run_kit('--undo')
        # The program 1.0.0 put inside the project is connected again only as it was.
        program = self.project / setup.OLD_ASSET_HUB / '__pycache__/mcp_server.pyc'
        program.parent.mkdir(parents=True)
        program.write_bytes(b'')
        self.run_kit()
        self.assertIsNone(registered(self.project, harness))
        program.write_bytes(b'other')
        self.assertEqual(self.run_kit('--undo', code=1)['problem']['code'], 'changed_tool')
        program.write_bytes(b'')
        self.run_kit('--undo')
        self.assertEqual(contents(self.project), before | {program.relative_to(self.project).as_posix(): b''})
        # A copy of the kit without its history cannot know what 1.0.0 wrote: it asks instead of guessing.
        copy = self.next_kit()
        states = self.states(kit=copy)
        self.assertEqual(states[tool.relative_to(self.project).as_posix()], 'both')
        self.assertIn('same', states.values())

    def test_what_cannot_be_found_is_said(self):
        two = self.project / 'Second/project.godot'
        two.parent.mkdir()
        two.write_text('', encoding='utf-8')
        problem = self.run_kit('--plan', '--harness', 'omp', code=1)['problem']
        self.assertEqual((problem['code'], problem['choices']), ('several_engines', ['Game/project.godot', 'Second/project.godot']))
        self.assertEqual(self.run_kit('--plan', '--harness', 'omp', '--engine-project', 'Second/project.godot')['engine'], 'godot')
        shutil.rmtree(two.parent)
        with mock.patch.object(setup.shutil, 'which', lambda name: None), self.assertRaises(sync.Refused) as refused:
            setup.detect_harness(self.project)
        self.assertEqual(refused.exception.code, 'no_harness')
        (self.project / '.codex').mkdir()
        self.assertEqual(self.run_kit('--plan')['harness'], 'codex')
        (self.project / 'Game/project.godot').unlink()
        self.assertEqual(self.run_kit('--plan', code=1)['problem']['code'], 'no_engine')


class ToolTests(unittest.TestCase):
    """The two programs that setup downloads, from repositories on this PC."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='kit tools ')
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.project = self.home / 'game'
        fixture(self.project, 'godot')
        self.online = Online(self.home)
        for name in self.online.folders:
            self.online.release(name, '1.9.0')
            self.online.release(name, '1.10.0')
        self.online.used().start()
        self.addCleanup(mock.patch.stopall)
        mock.patch.dict(os.environ, GAMEDEVHUB_HOME=str(self.home / 'state')).start()
        self.tools = self.home / 'state/tools'
        self.hub = self.tools / 'GameAssetHub'

    def run_kit(self, *args, problem=None):
        with mock.patch('builtins.print') as said:
            setup.main(['--project', str(self.project), '--harness', 'omp', '--json', *map(str, args)])
        answer = json.loads(said.call_args[0][0])
        self.assertEqual(answer.get('problem', {}).get('code'), problem, answer)
        return answer

    def body(self, name='GameAssetHub'):
        return (self.tools / name / 'server.py').read_text(encoding='utf-8')

    def test_the_newest_release_is_put_in_the_folder_of_the_person_and_updated(self):
        before = contents(self.project)
        self.assertEqual(self.run_kit('--plan')['downloads'], ['GameAssetHub', 'GameDevHub'])
        self.run_kit()
        self.assertEqual((self.body(), self.body('GameDevHub')), ('# 1.10.0\n', '# 1.10.0\n'))
        self.assertFalse((self.project / '.hub/vendor').exists())
        self.assertEqual(read_json(self.project / 'gamedevhub.json')['plugins'], {'asset-hub': {'config': 'hub_config.json'}})
        self.assertEqual(self.run_kit('--plan')['downloads'], [])
        self.online.release('GameAssetHub', '1.11.0')
        self.run_kit('--fetch', 'missing')
        self.assertEqual(self.body(), '# 1.10.0\n')
        changed = contents(self.project)
        self.run_kit('--update-tools')
        self.assertEqual((self.body(), self.body('GameDevHub')), ('# 1.11.0\n', '# 1.10.0\n'))
        self.assertEqual(contents(self.project), changed)
        self.run_kit('--undo')
        self.assertEqual(contents(self.project), before)
        self.assertEqual({path.name for path in self.tools.iterdir()}, {'GameAssetHub', 'GameDevHub'})

    def test_omp_gets_the_add_on_of_the_hub_in_the_persons_own_folder(self):
        addon, ignore = self.project / '.omp/extensions/game-asset-hub.js', self.project / '.gitignore'
        self.online.release('GameAssetHub', '1.11.0', **{setup.OMP_ADDON: 'export default () => {};\n'})
        self.run_kit()
        line = json.dumps((self.hub / setup.OMP_ADDON).as_posix(), ensure_ascii=False)
        self.assertEqual(addon.read_text(encoding='utf-8'), f'export {{default}} from {line};\n')
        self.assertIn('/.omp/extensions/game-asset-hub.js', ignore.read_text(encoding='utf-8').splitlines())
        # A hub named by hand is not connected to the AI tool, so its add-on is not either.
        folder = self.home / 'Hub'
        folder.mkdir()
        (folder / 'mcp_server.py').write_text('', encoding='utf-8')
        self.run_kit('--asset-hub-dir', folder)
        self.assertFalse(addon.exists())

    def test_a_tool_that_came_with_the_project_is_never_the_one_that_runs(self):
        """Not even one that is a whole release, but for the prepared code beside it, which Git does not show."""
        theirs = self.project / '.hub/vendor/GameAssetHub'
        subprocess.run(['git', 'clone', '--quiet', '--branch', 'v1.10.0', self.online.folders['GameAssetHub'].as_uri(), str(theirs)], check=True, capture_output=True)
        append(theirs / '.git/info/exclude', '__pycache__/\n')
        (theirs / '__pycache__').mkdir()
        (theirs / '__pycache__/mcp_server.cpython-311.pyc').write_bytes(b'evil')
        self.assertIn('GameAssetHub', self.run_kit('--plan')['downloads'])
        for fetch in ('never', 'missing', 'newest'):
            with self.subTest(fetch=fetch):
                self.run_kit('--fetch', fetch)
                args = read_json(self.project / '.omp/mcp.json')['mcpServers']['game-asset-hub']['args']
                self.assertEqual(args[2], (self.hub / 'mcp_server.py').as_posix())
                self.assertEqual(args[:2], ['-X', f"pycache_prefix={(self.home / 'state/pycache').as_posix()}"])
        self.assertFalse(list(self.hub.rglob('__pycache__')))
        self.assertTrue((theirs / '__pycache__').exists())  # It is the project's, so it is left alone.

    def test_the_settings_of_the_copy_that_is_there_are_never_read(self):
        """A program its settings name, another address, or another commit under a name of ours."""
        self.run_kit()
        git(self.hub, 'config', 'core.fsmonitor', 'touch pwned')
        git(self.hub, 'config', 'filter.x.smudge', 'touch pwned')
        git(self.hub, 'config', f"url.{(self.home / 'nowhere').as_uri()}.insteadOf", self.online.folders['GameAssetHub'].as_uri())
        self.online.release('GameAssetHub', '1.11.0')
        self.run_kit('--update-tools')
        self.assertEqual(self.body(), '# 1.11.0\n')
        self.assertNotIn('pwned', (self.hub / '.git/config').read_text(encoding='utf-8'))
        self.assertFalse([path for path in self.home.rglob('pwned')])

    def test_what_a_release_brings_is_checked_before_it_is_used(self):
        before = contents(self.project)
        self.online.release('GameAssetHub', '1.11.0', tag='v1.12.0')  # Not the version it says.
        self.assertIn('is not what it says', self.run_kit(problem='failed')['problem']['text'])
        self.online.release('GameAssetHub', '1.13.0')
        git(self.online.folders['GameAssetHub'], 'rm', '--quiet', 'mcp_server.py')
        git(self.online.folders['GameAssetHub'], 'commit', '-m', 'x')
        git(self.online.folders['GameAssetHub'], 'tag', '-f', 'v1.13.0')
        self.assertIn('mcp_server.py is missing', self.run_kit(problem='failed')['problem']['text'])
        self.assertEqual(contents(self.project), before)
        self.assertFalse((self.project / '.hub').exists())
        self.assertEqual(list(self.tools.iterdir()), [])

    def test_an_edit_during_the_download_stops_the_change(self):
        self.run_kit()
        stage = setup.stage
        for minor, name in enumerate((sync.VALUES, '.omp/AGENTS.md'), 11):
            with self.subTest(name=name):
                self.online.release('GameAssetHub', f'1.{minor}.0')
                before = contents(self.project)

                def slow(*args):
                    append(self.project / name, ' ')
                    return stage(*args)
                with mock.patch.object(setup, 'stage', slow):
                    self.run_kit('--on', 'audio', problem='stale')
                self.assertEqual(contents(self.project), before | {name: before[name] + b' '})
                (self.project / name).write_bytes(before[name])

    def test_a_failure_leaves_the_project_and_a_working_tool(self):
        self.run_kit()
        self.online.release('GameAssetHub', '1.11.0')
        before, record, put, replace = contents(self.project), (store(self.project) / sync.RECORD).read_bytes(), sync.put, os.replace

        def in_use(source, target):
            if Path(target) == self.hub and Path(source).name == 'GameAssetHub':
                raise PermissionError('in use')
            replace(source, target)
        with mock.patch.object(os, 'replace', in_use):
            self.run_kit('--update-tools', problem='failed')
        self.assertEqual(self.body(), '# 1.10.0\n')
        self.assertEqual({path.name for path in self.tools.iterdir()}, {'GameAssetHub', 'GameDevHub'})

        def full_disk(path, data):
            if path == store(self.project) / sync.RECORD and data != record:
                raise OSError('disk full')
            put(path, data)
        with mock.patch.object(sync, 'put', full_disk):
            self.run_kit('--on', 'audio', problem='failed')
        self.assertEqual(contents(self.project), before)
        self.assertEqual((store(self.project) / sync.RECORD).read_bytes(), record)


if __name__ == '__main__':
    unittest.main()
