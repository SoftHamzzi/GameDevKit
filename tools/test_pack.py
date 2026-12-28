import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pack

HOME, OTHER = '.claude/skills/art', '.omp/skills/art'


class PackTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.project = self.folder / 'game'
        self.project.mkdir()
        self.one = self.release('1.zip', **{'SKILL.md': 'one\n', 'pages/a.md': 'a\n', 'pages/old.md': 'old\n', 'VERSION': '1.0.0\n'})
        self.two = self.release('2.zip', **{'SKILL.md': 'two\n', 'pages/a.md': 'a, better\n', 'VERSION': '2.0.0\n'})

    def release(self, name, **files):
        with zipfile.ZipFile(self.folder / name, 'w') as packed:
            for path, text in files.items():
                packed.writestr(path, text)
        return str(self.folder / name)

    def pack(self, *args, project=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            pack.main([f'--project={project or self.project}', '--name=art', f"--state={self.folder / 'state'}", *args])
        return json.loads(out.getvalue())

    def install(self, new, *into, take=()):
        where = [f'--new={new}', *(part for folder, before in into for part in ('--into', folder, before))]
        plan = self.pack(*where, '--plan')
        return plan, self.pack(*where, f"--apply={plan['id']}", *(f'--take={path}' for path in take))

    def text(self, path):
        return (self.project / path).read_text(encoding='utf-8')

    def test_a_folder_is_installed_updated_and_taken_back(self):
        plan, done = self.install(self.one, (HOME, '-'), (OTHER, '-'))
        self.assertEqual(({row['state'] for row in plan['files']}, len(done['written'])), ({'add'}, 8))
        (self.project / HOME / 'SKILL.md').write_bytes(b'one\r\n')  # Only the line ends changed.
        plan, done = self.install(self.two, (HOME, self.one), (OTHER, self.one))
        self.assertEqual({row['path'].removeprefix(HOME + '/'): row['state'] for row in plan['files'] if row['path'].startswith(HOME)},
                         {'SKILL.md': 'update', 'VERSION': 'update', 'pages/a.md': 'update', 'pages/old.md': 'remove'})
        self.assertEqual((self.text(HOME + '/SKILL.md'), (self.project / OTHER / 'pages/old.md').exists()), ('two\n', False))
        self.assertEqual(self.pack('--undo')['kept'], [])
        self.assertEqual((self.text(HOME + '/SKILL.md'), self.text(OTHER + '/pages/old.md')), ('one\n', 'old\n'))
        self.assertEqual(self.pack('--undo')['problem']['code'], 'nothing_to_undo')

    def test_a_file_both_sides_changed_is_kept_unless_chosen(self):
        self.install(self.one, (HOME, '-'))
        for name in ('SKILL.md', 'pages/a.md', 'pages/old.md'):
            (self.project / HOME / name).write_text('mine\n')
        plan, _ = self.install(self.two, (HOME, self.one), take=[HOME + '/SKILL.md'])
        states = {row['path'].removeprefix(HOME + '/'): row for row in plan['files']}
        self.assertEqual({name: row['state'] for name, row in states.items()}, {'SKILL.md': 'both', 'VERSION': 'update', 'pages/a.md': 'both', 'pages/old.md': 'yours'})
        self.assertEqual(states['SKILL.md']['diff'], [['-', 'mine'], ['+', 'two']])
        self.assertEqual([self.text(f'{HOME}/{name}') for name in ('SKILL.md', 'pages/a.md', 'pages/old.md')], ['two\n', 'mine\n', 'mine\n'])
        plan, done = self.install(self.two, (HOME, self.two))  # The kept file is the person's own from now on.
        self.assertEqual(({row['state'] for row in plan['files']}, done['written']), ({'same', 'yours'}, []))

    def test_what_does_not_fit_writes_nothing(self):
        where = (f'--new={self.one}', '--into', HOME, '-')
        plan = self.pack(*where, '--plan')
        (self.project / HOME).mkdir(parents=True)
        (self.project / HOME / 'SKILL.md').write_text('mine\n')
        self.assertEqual(self.pack(*where, f"--apply={plan['id']}")['problem']['code'], 'stale')
        out = self.release('out.zip', **{'../../../../out.md': 'x'})
        self.assertEqual(self.pack(f'--new={out}', '--into', HOME, '-', '--plan')['problem']['code'], 'unsafe_path')
        self.assertEqual([path.name for path in self.project.rglob('*') if path.is_file()], ['SKILL.md'])


if __name__ == '__main__':
    unittest.main()
