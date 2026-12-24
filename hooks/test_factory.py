import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = str(pathlib.Path(__file__).with_name("factory.py"))

TASKS = """# Tasks
## Phase 1: One
Jira: FT-2
Depends: none
- [X] T001 a
- [ ] T002 b
## Phase 2: Two
Jira: FT-3
Depends: FT-2
- [ ] T003 c
## Dependencies & Execution Order
US1 then US2.
"""


class Factory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = pathlib.Path(temp.name)
        self.write(".factory.json", '{"jiraProject": "FT"}')

    def write(self, path, text):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def spec(self, root="", done=("clarify", "analyze"), tasks=TASKS, plan=True, spec="# X\n\nEpic: FT-1\n"):
        folder = f"{root}specs/001-x"
        self.write(f"{folder}/spec.md", spec)
        self.write(f"{folder}/factory.json", json.dumps({"done": list(done)}))
        if plan:
            self.write(f"{folder}/plan.md", "plan")
        if tasks:
            self.write(f"{folder}/tasks.md", tasks)

    def run_script(self, command):
        return subprocess.run([sys.executable, "-I", SCRIPT, command], cwd=self.repo, text=True, capture_output=True)

    def one(self):
        (found,) = json.loads(self.run_script("stage").stdout)["features"]
        return found

    def test_stages(self):
        for want, kwargs in {
            "clarify": {"done": (), "plan": False, "tasks": ""},
            "plan": {"done": ("clarify",), "plan": False, "tasks": ""},
            "tasks": {"tasks": ""},
            "analyze": {"done": ("clarify",)},
            "cards": {"tasks": TASKS.replace("Jira: FT-3\n", "")},
            "build": {},
        }.items():
            with self.subTest(want):
                for old in self.repo.glob("specs/001-x/*"):
                    old.unlink()
                self.spec(**kwargs)
                self.assertEqual(self.one()["stage"], want)

    def test_cards_and_clean_lint(self):
        self.spec()
        found = self.one()
        self.assertEqual([(c["key"], c["depends"], c["done"], c["total"]) for c in found["cards"]],
                         [("FT-2", [], 1, 2), ("FT-3", ["FT-2"], 0, 1)])
        self.assertEqual(found["epic"], "FT-1")
        lint = self.run_script("lint")
        self.assertEqual((lint.returncode, lint.stdout), (0, "No problems.\n"))

    def test_lint_problems(self):
        for want, kwargs in {
            "no `Epic:": {"spec": "# X\n"},
            "NEEDS CLARIFICATION": {"spec": "Epic: FT-1\n[NEEDS CLARIFICATION: which?]\n"},
            "used twice: T001": {"tasks": TASKS.replace("T003", "T001")},
            "phase has no tasks": {"tasks": TASKS + "## Phase 3: Empty\n"},
            "more than one phase: FT-2": {"tasks": TASKS.replace("Jira: FT-3", "Jira: FT-2")},
            "not in Jira project FT": {"tasks": TASKS.replace("FT-3", "ZZ-3")},
            "FT-3 has no `Depends:`": {"tasks": TASKS.replace("Depends: FT-2\n", "")},
            "FT-9, which is not a card": {"tasks": TASKS.replace("Depends: FT-2", "Depends: FT-9")},
            "cycle: FT-2 -> FT-3 -> FT-2": {"tasks": TASKS.replace("Depends: none", "Depends: FT-3")},
        }.items():
            with self.subTest(want):
                self.spec(**kwargs)
                lint = self.run_script("lint")
                self.assertEqual(lint.returncode, 1)
                self.assertIn(want, lint.stdout)

    def status(self):
        return (self.repo / "specs/001-x/spec.md").read_text().split("**Status**: ")[1].strip()

    def test_approve_once_clarify_is_behind(self):
        draft = "Epic: FT-1\n**Status**: Draft\n"
        self.spec(spec=draft, done=(), plan=False, tasks="")
        self.run_script("approve")
        self.assertEqual(self.status(), "Draft")
        self.spec(spec=draft)
        self.assertIn("still Draft", self.run_script("lint").stdout)
        self.run_script("approve")
        self.assertEqual(self.status(), "Approved")

    def test_complete_only_on_the_last_card(self):
        fake = self.repo / "bin"
        self.write("bin/git", "#!/bin/sh\necho FT-3-two\n")
        self.write("bin/gh", '#!/bin/sh\ncat "$(dirname "$0")/prs"\n')
        for name in ("git", "gh"):
            (fake / name).chmod(0o755)
        self.spec(spec="Epic: FT-1\n**Status**: Approved\n")
        env = {**os.environ, "PATH": f"{fake}{os.pathsep}{os.environ['PATH']}"}
        for prs, want in (([], "Approved"), ([{"headRefName": "FT-2-one", "state": "CLOSED"}], "Approved"),
                          ([{"headRefName": "FT-2-one", "state": "OPEN"}], "Complete")):
            self.write("bin/prs", json.dumps(prs))
            subprocess.run([sys.executable, "-I", SCRIPT, "complete"], cwd=self.repo, env=env, check=True,
                           capture_output=True)
            self.assertEqual(self.status(), want)

    def test_finished_cards_need_no_depends_line(self):
        self.spec(tasks=TASKS.replace("Depends: FT-2\n", "").replace("[ ] T003", "[X] T003"))
        self.assertEqual(self.run_script("lint").returncode, 0)

    def test_worktrees_are_listed_from_the_main_checkout(self):
        self.spec(".claude/worktrees/x/")
        self.assertEqual(self.one()["worktree"], ".claude/worktrees/x")

    def test_outside_a_factory_repo(self):
        (self.repo / ".factory.json").unlink()
        self.assertEqual(self.run_script("stage").returncode, 2)


unittest.main()
