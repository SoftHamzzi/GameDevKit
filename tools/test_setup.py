import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import setup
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


class SetupTests(unittest.TestCase):
    def matrix(self, engine, harness):
        with tempfile.TemporaryDirectory(prefix='hub setup ') as tmp:
            project = Path(tmp)
            marker, content = fixture(project, engine)
            overrides = project / 'options.json'
            overrides.write_text('{"TOOLS_DIR":"Pipeline Tools","GAME_TITLE":"Observatory"}', encoding='utf-8')
            checkout, dashboard = project / 'offline checkout', project.parent / 'offline dashboard'
            args = (ROOT / 'setup.py', '--project', project, '--engine', engine, '--harness', harness,
                    '--values', overrides, '--offline', '--asset-hub-dir', checkout, '--dashboard-dir', dashboard)
            outcome = command(*args)
            self.assertEqual(outcome.returncode, 0, outcome.stderr + outcome.stdout)
            self.assertIn('verify OK', outcome.stdout)
            self.assertFalse(checkout.exists())
            data = read_json(project / '.hub/values.json')
            self.assertEqual(data['ENGINE_PROJECT_FILE'], marker)
            tools = project / 'Pipeline Tools'
            config = project / 'hub_config.json'
            hub = read_json(config)
            self.assertEqual(hub['title'], 'Observatory')
            # The hub refuses ".." and overlapping folders: engine content is named once, outside the libraries.
            self.assertEqual(hub['roots'], {'SourceArt': 'SourceArt', 'SourceAudio': 'SourceAudio'})
            self.assertEqual((hub['engine'], hub['content']), (engine, Path(content).as_posix()))
            self.assertTrue(all((project / v).is_dir() for v in (*hub['roots'].values(), hub['content'])))
            entry = project / HARNESSES[harness]
            if harness == 'codex':
                server = tomllib.loads(entry.read_text(encoding='utf-8'))['mcp_servers']['game-asset-hub']
                self.assertFalse((project / '.codex/config.toml').exists())
            elif harness == 'mixdog':
                spec = read_json(entry)
                self.assertEqual(spec['name'], 'game-asset-hub')
                server = spec['server']
            else:
                server = read_json(entry)['mcpServers']['game-asset-hub']
            self.assertEqual(server['command'], 'python')
            self.assertEqual(server['args'], [(checkout / 'mcp_server.py').as_posix(), '--config', config.as_posix()])
            self.assertEqual(read_json(project / 'gamedevhub.json'),
                             {'name': 'Observatory', 'engine': engine, 'engine_dir': '.' if engine == 'unity' else 'Game', 'docs': 'DOCS',
                              'asset_hub': {'server': 'offline checkout/server.py', 'config': 'hub_config.json'}})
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
            verified = command(*args, '--verify')
            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertIn('verify OK', verified.stdout)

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

    def test_existing_files_and_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            fixture(project, 'unreal')
            agent = project / 'AGENTS.md'
            agent.write_text('keep me', encoding='utf-8')
            args = (ROOT / 'setup.py', '--project', project, '--harness', 'omp',
                    '--no-install-asset-hub', '--no-install-dashboard')
            result = command(*args)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn('AGENTS.md', result.stderr)
            self.assertFalse((project / '.hub').exists())
            self.assertEqual(agent.read_text(encoding='utf-8'), 'keep me')
            installed = command(*args, '--force')
            self.assertEqual(installed.returncode, 0, installed.stderr)
            self.assertFalse((project / 'gamedevhub.json').exists())
            self.assertFalse((project / 'tools/GameAssetHub').exists())
            agent.write_text('changed', encoding='utf-8')
            verified = command(*args, '--verify')
            self.assertEqual(verified.returncode, 1, verified.stdout)
            self.assertIn('verify failed: AGENTS.md', verified.stderr)

    def test_merge_mcp_preserves_other_servers(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            fixture(project, 'godot')
            existing = {'notes': 'local', 'mcpServers': {'unrelated': {'command': 'example'}}}
            path = project / '.mcp.json'
            path.write_text(json.dumps(existing), encoding='utf-8')
            result = command(ROOT / 'setup.py', '--project', project, '--harness', 'claude-code', '--offline')
            self.assertEqual(result.returncode, 0, result.stderr)
            actual = read_json(path)
            self.assertEqual(actual['notes'], existing['notes'])
            self.assertEqual(actual['mcpServers']['unrelated'], existing['mcpServers']['unrelated'])
            self.assertIn('game-asset-hub', actual['mcpServers'])
            repeated = command(ROOT / 'setup.py', '--project', project, '--harness', 'claude-code',
                               '--offline', '--verify')
            self.assertEqual(repeated.returncode, 0, repeated.stderr)

    def test_fetches_the_newest_release_and_updates_it(self):
        def git(folder, *args):
            subprocess.run(['git', '-C', str(folder), '-c', 'user.name=t', '-c', 'user.email=t@example.com', *args], check=True, capture_output=True)

        with tempfile.TemporaryDirectory() as tmp:
            source, checkout = Path(tmp).resolve() / 'source', Path(tmp).resolve() / 'project/vendor/Tool'
            source.mkdir()
            git(source, 'init')

            def commit(body, tag=None):
                (source / 'server.py').write_text(body, encoding='utf-8')
                git(source, 'add', '.')
                git(source, 'commit', '-m', body)
                if tag:
                    git(source, 'tag', tag)

            commit('# unreleased')
            with self.assertRaisesRegex(ValueError, 'No released version'):
                setup.fetch_release('git', source.as_uri(), checkout)
            commit('# nine', 'v1.9.0')
            commit('# ten', 'v1.10.0')
            commit('# after the release')
            setup.fetch_release('git', source.as_uri(), checkout)
            self.assertEqual((checkout / 'server.py').read_text(encoding='utf-8'), '# ten')
            commit('# eleven', 'v1.11.0')
            setup.fetch_release('git', source.as_uri(), checkout)
            self.assertEqual((checkout / 'server.py').read_text(encoding='utf-8'), '# eleven')

    def test_a_chosen_folder_is_used_as_it_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            project, dashboard = Path(tmp).resolve() / 'game', Path(tmp).resolve() / 'dashboard'
            fixture(project, 'godot')
            dashboard.mkdir()
            args = (ROOT / 'setup.py', '--project', project, '--harness', 'claude-code', '--no-install-asset-hub', '--dashboard-dir', dashboard)
            refused = command(*args)
            self.assertEqual(refused.returncode, 1)
            self.assertIn('is not a GameDevHub folder', refused.stderr)
            self.assertFalse((project / 'gamedevhub.json').exists())
            (dashboard / 'server.py').write_text('', encoding='utf-8')
            installed = command(*args)
            self.assertEqual(installed.returncode, 0, installed.stderr)
            self.assertNotIn('asset_hub', read_json(project / 'gamedevhub.json'))
            self.assertFalse((project / '.hub/vendor').exists())


if __name__ == '__main__':
    unittest.main()
