import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = str(pathlib.Path(__file__).with_name("factory.py"))
TREE = ".claude/worktrees/x"

TASKS = """# Tasks

## 1. One
Jira: FT-2
Depends: none
- [x] 1.1 a
- [ ] 1.2 b

## 2. Two
Jira: FT-3
Depends: FT-2
- [ ] 2.1 c

## Workflow follow-up
- Archive it.
"""

# Stands in for the real CLI: validation says what the `issues` file says, archiving moves the folder.
OPENSPEC = """#!/bin/sh
here=$(dirname "$0")
if [ "$1" = validate ]; then cat "$here/issues"; exit; fi
mv "openspec/changes/$2" "openspec/changes/archive/2026-01-02-$2"
echo '{"archive": {"archivedAs": "2026-01-02-'$2'", "specsUpdated": true}}'
"""


class Factory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = pathlib.Path(temp.name).resolve()
        self.repo = self.top / "repo"
        self.write(".factory.json", '{"jiraProject": "FT"}')
        self.tool("openspec", OPENSPEC)
        self.issues([])

    def write(self, path, text):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def tool(self, name, text):
        path = self.top / "bin" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)

    def issues(self, issues):
        (self.top / "bin" / "issues").write_text(json.dumps({"items": [{"issues": issues}]}))

    def change(self, root="", name="x", tasks=TASKS, proposal="# X\n\nEpic: FT-1\n", specs=True):
        folder = f"{root}openspec/changes/{name}"
        self.write(f"{folder}/proposal.md", proposal)
        self.write(f"{root}openspec/changes/archive/.gitkeep", "")
        if specs:
            self.write(f"{folder}/specs/thing/spec.md", "spec")
        if tasks:
            self.write(f"{folder}/tasks.md", tasks)

    def script(self, command, cwd=""):
        env = {**os.environ, "PATH": f"{self.top / 'bin'}{os.pathsep}{os.environ['PATH']}"}
        return subprocess.run([sys.executable, "-I", SCRIPT, command], cwd=self.repo / cwd, env=env, text=True,
                              capture_output=True)

    def features(self, cwd=""):
        return json.loads(self.script("stage", cwd).stdout)["features"]

    def test_stages(self):
        for want, kwargs in {
            "propose": {"tasks": ""},
            "cards": {"tasks": TASKS.replace("Jira: FT-3\n", "")},
            "build": {},
        }.items():
            with self.subTest(want):
                self.change(name=want, **kwargs)
        self.change(name="no-specs", specs=False)
        self.assertEqual({f["feature"]: f["stage"] for f in self.features()},
                         {"propose": "propose", "cards": "cards", "build": "build", "no-specs": "propose"})
        self.write("openspec/changes/no-specs/.openspec.yaml", "schema: spec-driven\nskip_specs: true\n")
        self.assertEqual({f["feature"]: f["stage"] for f in self.features()}["no-specs"], "build")

    def test_cards_and_clean_lint(self):
        self.change()
        (found,) = self.features()
        self.assertEqual([(c["key"], c["depends"], c["done"], c["total"]) for c in found["cards"]],
                         [("FT-2", [], 1, 2), ("FT-3", ["FT-2"], 0, 1)])
        self.assertEqual(found["epic"], "FT-1")
        lint = self.script("lint")
        self.assertEqual((lint.returncode, lint.stdout), (0, "No problems.\n"))

    def test_lint_problems(self):
        for want, kwargs in {
            "no `Epic:": {"proposal": "# X\n"},
            "used twice: 1.1": {"tasks": TASKS.replace("2.1", "1.1")},
            "group has no tasks": {"tasks": TASKS + "## 3. Empty\n"},
            "outside any": {"tasks": TASKS.replace("# Tasks\n", "# Tasks\n- [ ] 0.1 stray\n")},
            "more than one group: FT-2": {"tasks": TASKS.replace("Jira: FT-3", "Jira: FT-2")},
            "not in Jira project FT": {"tasks": TASKS.replace("FT-3", "ZZ-3")},
            "FT-3 has no `Depends:`": {"tasks": TASKS.replace("Depends: FT-2\n", "")},
            "FT-9, which is not a card": {"tasks": TASKS.replace("Depends: FT-2", "Depends: FT-9")},
            "cycle: FT-2 -> FT-3 -> FT-2": {"tasks": TASKS.replace("Depends: none", "Depends: FT-3")},
        }.items():
            with self.subTest(want):
                self.change(**kwargs)
                lint = self.script("lint")
                self.assertEqual(lint.returncode, 1)
                self.assertIn(want, lint.stdout)

    def test_questions_must_be_recorded_before_cards(self):
        none = TASKS.replace("Jira: FT-2\n", "").replace("Jira: FT-3\n", "")
        self.change(tasks=none)
        self.assertIn("no `## Decisions`", self.script("lint").stdout)
        self.change(tasks=none, proposal="Epic: FT-1\n\n## Decisions\n\n## Assumptions\n\n- One\n")
        self.assertIn("no `## Decisions`", self.script("lint").stdout)
        self.change(tasks=none, proposal="Epic: FT-1\n\n## Decisions\n\n- Where? Home.\n\n## Assumptions\n\nNone\n")
        self.assertEqual(self.script("lint").stdout, "No problems.\n")

    def test_lint_includes_openspec_errors_only(self):
        self.change()
        self.issues([{"level": "ERROR", "path": "thing", "message": "no scenario"}, {"level": "WARNING", "message": "long"}])
        self.assertEqual(self.script("lint").stdout, "x: thing: no scenario\n")

    def test_finished_cards_need_no_depends_line(self):
        self.change(tasks=TASKS.replace("Depends: FT-2\n", "").replace("[ ] 2.1", "[X] 2.1"))
        self.assertEqual(self.script("lint").returncode, 0)

    def test_a_worktree_has_only_its_own_change(self):
        self.write(f"{TREE}/.factory.json", '{"jiraProject": "FT"}')
        self.change(f"{TREE}/")
        self.change(f"{TREE}/", name="other")
        self.assertEqual([(f["feature"], f["worktree"]) for f in self.features()], [("x", TREE)])
        self.assertEqual([(f["feature"], f["worktree"]) for f in self.features(TREE)], [("x", "")])

    def test_a_new_worktree_shows_before_its_change_exists(self):
        self.write(f"{TREE}/openspec/config.yaml", "schema: spec-driven\n")
        self.tool("git", "#!/bin/sh\necho other\n")
        self.assertEqual(self.features(), [])
        self.tool("git", "#!/bin/sh\necho spec/x\n")
        self.assertEqual([(f["feature"], f["stage"], f["written"]) for f in self.features()], [("x", "propose", [])])
        self.write(f"{TREE}/openspec/changes/x/proposal.md", "# X\n")
        (found,) = self.features()
        self.assertEqual((found["stage"], found["written"], found["problems"]), ("propose", ["proposal"], []))

    def test_archive_waits_for_every_task_and_a_card_branch(self):
        self.write(f"{TREE}/.factory.json", '{"jiraProject": "FT"}')
        done = TASKS.replace("[ ]", "[x]")
        for branch, tasks, want in (("FT-3-two", TASKS, "unfinished"), ("spec/x", done, "not a card"),
                                    ("FT-3-two", done, "changes/archive/2026-01-02-x openspec/specs"),
                                    ("FT-3-two", None, "already is")):
            with self.subTest(want):
                self.tool("git", f"#!/bin/sh\necho {branch}\n")
                if tasks:
                    self.change(f"{TREE}/", tasks=tasks)
                ran = self.script("archive", TREE)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertIn(want, ran.stdout)
        (found,) = self.features()
        self.assertEqual((found["archived"], found["stage"], len(found["cards"])), (True, "build", 2))

    def test_verify_stops_at_the_first_failure(self):
        for config, code, want in (('{"jiraProject": "FT"}', 0, "nothing was checked"), ('{"verify": "npm test"}', 2, ""),
                                   ("{", 2, ""), ('{"verify": ["echo one", "exit 3", "echo two"]}', 1, "`exit 3` exited with 3")):
            with self.subTest(config):
                self.write(".factory.json", config)
                ran = self.script("verify")
                self.assertEqual(ran.returncode, code)
                self.assertIn(want, ran.stdout)
        self.assertIn("\none\n", ran.stdout)
        self.assertNotIn("\ntwo\n", ran.stdout)

    def test_outside_a_factory_repo(self):
        (self.repo / ".factory.json").unlink()
        self.assertEqual(self.script("stage").returncode, 2)


unittest.main()
