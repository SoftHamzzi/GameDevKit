"""Tests for render.py example-value guard: python -B -m unittest discover -s tools -p "test_*.py"."""
import json
import tempfile
import unittest
from pathlib import Path

import render


class UnsetValueTests(unittest.TestCase):
    def test_used_example_value_fails(self):
        vals = {"AGENT_AUDIO_HOME": "<local data directory>"}
        with self.assertRaises(render.ContractError) as cm:
            render.fill_values('"home": "{{AGENT_AUDIO_HOME}}"', vals, set(), "mcp.json")
        self.assertIn("AGENT_AUDIO_HOME", str(cm.exception))

    def test_unused_example_value_is_ignored(self):
        vals = {"ANTHROPIC_ACCOUNT_ID_PRIMARY": "<omp only, multi-account on: omp usage --json>", "TOOLS_DIR": "tools"}
        self.assertEqual(render.fill_values("v={{TOOLS_DIR}}", vals, set()), "v=tools")

    def test_value_in_off_section_is_ignored(self):
        vals = {"ANTHROPIC_ACCOUNT_ID_PRIMARY": "<omp only, multi-account on: omp usage --json>"}
        text = "a\n# >>> optional:multi-account\nid: {{ANTHROPIC_ACCOUNT_ID_PRIMARY}}\n# <<< optional:multi-account\nb"
        self.assertEqual(render.fill_values(text, vals, {"multi-account"}), "a\nb")

    def test_regex_lookbehind_value_is_not_a_marker(self):
        vals = {"TEXT_LITERAL_REGEX": r'(?<![A-Za-z])TEXT\("'}
        self.assertEqual(render.fill_values("r={{TEXT_LITERAL_REGEX}}", vals, set()), r'r=(?<![A-Za-z])TEXT\("')


class DataTests(unittest.TestCase):
    """A value can come with a project, so it must not become anything but a value."""
    EVIL = 'C:/x"; calc \'’ $(calc) \\'

    def fill(self, text, source, value=EVIL):
        return render.fill_values(text, {"VALUE": value}, set(), source)

    def test_it_stays_one_text_in_what_programs_read(self):
        self.assertEqual(json.loads(self.fill('{"a": "{{VALUE}}", "b": "x {{VALUE}}"}', "mcp.json.tmpl")), {"a": self.EVIL, "b": "x " + self.EVIL})
        self.assertEqual(json.loads(self.fill('{"a": {{VALUE}}}', "mcp.json.tmpl")), {"a": self.EVIL})
        self.assertEqual(self.fill("$a = '{{VALUE}}'", "x.ps1"), "$a = '" + self.EVIL.replace("'", "''").replace("’", "’’") + "'")
        self.assertEqual(self.fill("a: {{VALUE}}", "config.yml.tmpl", "x: [b]"), 'a: "x: [b]"')
        self.assertEqual(self.fill("a: {{VALUE}}", "config.yml.tmpl", "x # b"), 'a: "x # b"')
        for source in ("tool.py", Path("guard.ts"), "Tests.cs"):
            with self.assertRaises(render.ContractError):
                self.fill("a = '{{VALUE}}'", source)

    def test_an_ordinary_value_is_written_as_before(self):
        for source, text, value in (("a.json", '"{{VALUE}}"', "C:/My Game"), ("a.json", "{{VALUE}}", "false"), ("a.yml.tmpl", "{{VALUE}}", "vendor/model-5.1:high"),
                                    ("a.yml", "{{VALUE}}", "D:/Tools (x64)/a"), ("a.ps1", "'{{VALUE}}'", "C:/Program Files/UE"), ("a.cs", "{{VALUE}}", "My.Game"), ("a.md", "{{VALUE}}", self.EVIL)):
            with self.subTest(source=source, value=value):
                self.assertEqual(self.fill(text, source, value), text.replace("{{VALUE}}", value))

    def test_a_value_is_one_line(self):
        for end in "\n\r\x00\u2028":
            with self.assertRaises(render.ContractError) as problem:
                render.resolve_values({"GAME_TITLE": f"a{end}b"})
            self.assertIn("GAME_TITLE", str(problem.exception))


class UnityProjectPathTests(unittest.TestCase):
    def test_repo_root_has_no_trailing_dot(self):
        vals = render.resolve_values({"PROJECT_ROOT": "C:/Work/G", "UNITY_PROJECT_DIR": "."})
        self.assertEqual(vals["UNITY_PROJECT_PATH"], "C:/Work/G")

    def test_subfolder_is_joined(self):
        vals = render.resolve_values({"PROJECT_ROOT": "C:/Work/G", "UNITY_PROJECT_DIR": "./Game/"})
        self.assertEqual(vals["UNITY_PROJECT_PATH"], "C:/Work/G/Game")

    def test_explicit_value_wins_and_other_engines_get_nothing(self):
        vals = render.resolve_values({"PROJECT_ROOT": "C:/W", "UNITY_PROJECT_DIR": ".", "UNITY_PROJECT_PATH": "D:/U"})
        self.assertEqual(vals["UNITY_PROJECT_PATH"], "D:/U")
        self.assertNotIn("UNITY_PROJECT_PATH", render.resolve_values({"PROJECT_ROOT": "C:/W"}))

    def test_commit_style_defaults_and_values_file_wins(self):
        self.assertEqual(render.resolve_values({})["COMMIT_STYLE"], "Concise imperative subjects.")
        self.assertEqual(render.resolve_values({"COMMIT_STYLE": "feat: 요약"})["COMMIT_STYLE"], "feat: 요약")


class AppendDedupeTests(unittest.TestCase):
    OLD = "# Unity\n/[Ll]ibrary/\n*.csproj\n"

    def test_present_lines_and_their_comments_are_dropped(self):
        text = "# --- kit: engine ---\n# libs\n/[Ll]ibrary/\n# ide\n*.csproj\n# new\n/[Rr]ecordings/\n\n# --- kit: tools ---\n__pycache__/\n"
        out, dropped = render.drop_present_lines(text, self.OLD)
        self.assertEqual(dropped, 2)
        self.assertEqual(out, "# --- kit: engine ---\n# new\n/[Rr]ecordings/\n\n# --- kit: tools ---\n__pycache__/\n")

    def test_section_with_nothing_new_is_dropped(self):
        out, dropped = render.drop_present_lines("# --- kit: engine ---\n/[Ll]ibrary/\n\n.env\n", self.OLD)
        self.assertEqual((out, dropped), (".env\n", 1))

    def test_everything_present_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".gitignore"
            p.write_text(self.OLD, encoding="utf-8")
            render.write_all([(p, "# again\n/[Ll]ibrary/\n")], Path(d), force=False, append=True)
            self.assertEqual(p.read_text(encoding="utf-8"), self.OLD)


if __name__ == "__main__":
    unittest.main()
