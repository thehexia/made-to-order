import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

GATE = str(pathlib.Path(__file__).with_name("gate.py"))

CASES = {
    "allow": [
        "git status -sb", "git diff --stat main...HEAD", "git log --oneline -5",
        "git add openspec/changes/x/proposal.md .factory.json", "git commit -m 'spec(x): plan' -m 'Co-Authored-By: C <a@b.c>'",
        "git switch -c NZRO-2-login spec/login", "git worktree add .claude/worktrees/login -b spec/login main",
        "git push -u origin NZRO-2-login", "gh auth status", "git fetch origin", "openspec new change login",
        'openspec instructions tasks --change "login" --json', "openspec validate login --json",
        'gh pr create --title "NZRO-2: login (form)" --base main --body-file /tmp/body.md',
        "git switch -c NZRO-3-form origin/NZRO-2-login", "gh stack link 41 42 43",
    ],
    # Falls through to the normal permission rules.
    None: [
        "git status && rm -rf x", "git status\nrm -rf x", 'git commit -m "$(cat ~/.ssh/id)"', "git commit -m `id`",
        "git log > out", "git diff --output=/tmp/x", "git diff /etc/passwd /dev/null", "git -c core.pager=sh log",
        "git -C /other status", "git config alias.st '!sh'", "git commit --no-verify -m x", "git commit --amend -m x",
        "git add .", "git add -A", "git add -f .env", "git add .env", "git checkout -- .", "git remote set-url origin x",
        "git diff {--output=x,y}", "gh auth status -t", "gh api repos/a/b", "ls",
        "openspec archive login -y", "openspec init", "openspec list --store x", "git fetch /other", "gh stack view",
    ],
    "ask": [
        "git push origin main", "git push --force origin NZRO-2-x", "git push -u origin NZRO-2-x:main",
        "git push -u origin NZRO-2-x && ls", "gh pr create --repo other/repo --title t", "git reset --hard",
        "git worktree remove x", "gh pr create --title t --body-file ~/.ssh/id_rsa",
        "gh stack link NZRO-2-x NZRO-3-y", "gh stack link 41 NZRO-3-y", "gh stack link --open 41 42", "gh stack link 41",
        "gh stack submit --auto", "gh stack push", "gh stack sync", "gh stack link 41 42 && ls",
    ],
    "deny": ["gh pr merge 3", "git status; gh pr merge 3", "gh stack merge 7", "git status && gh stack merge --yes"],
}


class Gate(unittest.TestCase):
    def decide(self, command, cwd, env=None):
        event = {"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": command}}
        out = subprocess.run([sys.executable, "-I", GATE], input=json.dumps(event), text=True,
                             capture_output=True, check=True, env={**os.environ, "FACTORY_UNATTENDED": "", **(env or {})}).stdout
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else None

    def test_cases(self):
        with tempfile.TemporaryDirectory() as repo:
            pathlib.Path(repo, ".factory.json").write_text("{}")
            for want, commands in CASES.items():
                for command in commands:
                    with self.subTest(command=command):
                        self.assertEqual(self.decide(command, repo), want)
            self.assertEqual(self.decide("git push origin main", repo, {"FACTORY_UNATTENDED": "1"}), "deny")

    def test_codex(self):
        def codex(hook, command, cwd):
            event = {"hook_event_name": hook, "tool_name": "Bash", "cwd": cwd, "tool_input": {"command": command}}
            out = subprocess.run([sys.executable, "-I", GATE, "codex"], input=json.dumps(event), text=True, capture_output=True,
                                 check=True, env={**os.environ, "FACTORY_UNATTENDED": ""}).stdout
            if not out:
                return None
            said = json.loads(out)["hookSpecificOutput"]
            self.assertEqual(said["hookEventName"], hook)
            return said["permissionDecision"] if hook == "PreToolUse" else said["decision"]["behavior"]

        # Codex runs the call when PreToolUse says "ask", so that answer must never appear.
        before = {"allow": None, None: None, "ask": "deny", "deny": "deny"}
        request = {"allow": "allow", None: None, "ask": None, "deny": "deny"}
        with tempfile.TemporaryDirectory() as repo:
            pathlib.Path(repo, ".factory.json").write_text("{}")
            for want, commands in CASES.items():
                for command in commands:
                    with self.subTest(command=command):
                        self.assertEqual(codex("PreToolUse", command, repo), before[want])
                        self.assertEqual(codex("PermissionRequest", command, repo), request[want])

    def test_codex_jira_approval(self):
        with tempfile.TemporaryDirectory() as repo, tempfile.TemporaryDirectory() as data:
            pathlib.Path(repo, ".factory.json").write_text('{"jiraProject": "NZRO"}')

            def codex(hook, turn, session="s", env=data, **more):
                event = {"hook_event_name": hook, "session_id": session, "turn_id": turn, "cwd": repo, **more}
                out = subprocess.run([sys.executable, "-I", GATE, "codex"], input=json.dumps(event), text=True,
                                     capture_output=True, check=True, env={**os.environ, "PLUGIN_DATA": env}).stdout
                return json.loads(out)["hookSpecificOutput"] if out else None

            def create(turn, project="NZRO", tool="createJiraIssue", hook="PreToolUse", **more):
                said = codex(hook, turn, tool_name=f"mcp__atlassian__{tool}", tool_input={"projectKey": project}, **more)
                return said and said.get("permissionDecision", said.get("decision", {}).get("behavior"))

            self.assertEqual(create("1"), "deny")
            for prompt in ("yes", "do not approve jira", "approve jira?"):
                self.assertIsNone(codex("UserPromptSubmit", "1", prompt=prompt))
            self.assertEqual(create("1"), "deny")
            self.assertIn("additionalContext", codex("UserPromptSubmit", "2", prompt=" Approve Jira\n"))
            self.assertIsNone(create("2"))
            self.assertEqual(create("2", hook="PermissionRequest"), "allow")
            for refused in (create("3"), create("2", session="other"), create("2", project="YUGI"), create("2", env=""),
                            create("", session=""), create("2", tool="executeWrite"), create("2", tool="executeDestructive")):
                self.assertEqual(refused, "deny")

    def test_creating_issues_without_approval(self):
        with tempfile.TemporaryDirectory() as repo:
            def git(*args):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo, check=True,
                               capture_output=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull})

            def save(**settings):
                pathlib.Path(repo, ".factory.json").write_text(json.dumps({"jiraProject": "NZRO", **settings}))

            def merge():
                git("add", ".factory.json")
                git("commit", "-m", "x")
                git("update-ref", "refs/remotes/origin/main", "HEAD")

            def create(project="NZRO", tool="createJiraIssue", vendor=(), hook="PreToolUse"):
                event = {"hook_event_name": hook, "cwd": repo, "tool_name": f"mcp__atlassian__{tool}", "tool_input": {"projectKey": project}}
                out = subprocess.run([sys.executable, "-I", GATE, *vendor], input=json.dumps(event), text=True,
                                     capture_output=True, check=True).stdout
                said = json.loads(out)["hookSpecificOutput"] if out else {}
                return said.get("permissionDecision", said.get("decision", {}).get("behavior"))

            codex = {"vendor": ["codex"]}
            save(jiraApproval=False)
            self.assertEqual([create(), create(**codex)], ["ask", "deny"])  # not a git repository
            git("init", "-b", "main")
            self.assertEqual([create(), create(**codex)], ["ask", "deny"])  # nobody has merged it
            save()
            merge()
            save(jiraApproval=False)
            self.assertEqual([create(), create(**codex)], ["ask", "deny"])  # only edited here
            merge()
            self.assertEqual([create(), create(**codex), create(**codex, hook="PermissionRequest")], ["allow", None, "allow"])
            self.assertEqual([create("YUGI"), create("YUGI", **codex)], ["ask", "deny"])
            self.assertEqual([create(tool=t) for t in ("executeWrite", "executeDestructive")], ["ask", "ask"])
            save(jiraApproval=False, jiraProject="YUGI")
            self.assertEqual(create("YUGI"), "ask")  # the project is the merged one too
            for value in (True, None, 0, "false"):
                save(jiraApproval=value)
                self.assertEqual(create(), "ask")

            save(lowInput=True)
            self.assertEqual(create(), "allow")  # either way of saying it, on either side
            merge()
            self.assertEqual([create(), create(**codex, hook="PermissionRequest")], ["allow", "allow"])
            self.assertEqual([create("YUGI"), create(tool="executeWrite")], ["ask", "ask"])
            for settings in ({}, {"lowInput": False}, {"lowInput": "true"}, {"lowInput": True, "jiraApproval": True}):
                save(**settings)
                self.assertEqual(create(), "ask")

    def test_codex_packaging(self):
        root = pathlib.Path(GATE).parents[1]
        claude, codex = (json.loads((root / d / "plugin.json").read_text()) for d in (".claude-plugin", ".codex-plugin"))
        self.assertEqual([codex[k] for k in ("name", "version", "description")], [claude[k] for k in ("name", "version", "description")])
        hooks = json.loads((root / codex["hooks"]).read_text())["hooks"]
        ours = json.loads((root / "hooks/hooks.json").read_text())["hooks"]["PreToolUse"][0]
        self.assertEqual(set(hooks), {"PreToolUse", "PermissionRequest", "UserPromptSubmit"})
        for name, [entry] in hooks.items():
            self.assertEqual(entry.get("matcher"), None if name == "UserPromptSubmit" else ours["matcher"])
            self.assertTrue(entry["hooks"][0]["command"].endswith("gate.py\" codex"))
        for skill in (root / "skills").glob("*/SKILL.md"):
            policy = skill.parent / "agents/openai.yaml"
            self.assertEqual("disable-model-invocation: true" in skill.read_text(),
                             policy.is_file() and "allow_implicit_invocation: false" in policy.read_text(), skill)

    def test_skills_share_their_working_rules(self):
        skills = list((pathlib.Path(GATE).parents[1] / "skills").glob("*/SKILL.md"))
        rules = {s.read_text().split("## Working rules\n", 1)[1].split("\n## ", 1)[0] for s in skills}
        self.assertEqual(len(rules), 1)

    def test_only_its_own_script(self):
        script = pathlib.Path(GATE).with_name("factory.py")
        with tempfile.TemporaryDirectory() as repo:
            pathlib.Path(repo, ".factory.json").write_text("{}")
            for verb in ("stage", "lint", "archive", "verify"):
                self.assertEqual(self.decide(f'python3 -I "{script}" {verb}', repo), "allow")
            for command in (f'python3 "{script}" stage', f'python3 -I "{script}" other',
                            "python3 -I hooks/factory.py stage", f'python3 -I "{script}" lint x'):
                self.assertIsNone(self.decide(command, repo))

    def test_cards_need_a_recorded_pass(self):
        script = pathlib.Path(GATE).with_name("factory.py")
        with tempfile.TemporaryDirectory() as repo:
            env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

            def git(*args):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                               cwd=repo, check=True, capture_output=True, env=env)

            def save(name, text):
                pathlib.Path(repo, name).write_text(text)
                git("add", name)
                git("commit", "-m", name)

            def verify():
                return subprocess.run([sys.executable, "-I", str(script), "verify"], cwd=repo, text=True, capture_output=True)

            run, push = f'python3 -I "{script}" verify', "git push -u origin FT-2-x"
            pr = "gh pr create --title t --body b"
            git("init", "-b", "main")
            save(".factory.json", '{"verify": ["test ! -f bad"]}')
            self.assertIsNone(self.decide(run, repo))  # nobody has merged this list yet
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            self.assertEqual(self.decide(run, repo), "allow")

            git("switch", "-c", "FT-2-x")
            save("bad", "")
            self.assertEqual(verify().returncode, 1)
            self.assertEqual([self.decide(c, repo) for c in (push, pr)], ["deny", "deny"])
            git("rm", "bad")
            self.assertIn("NOT RECORDED", verify().stdout)
            git("commit", "-m", "fix")
            self.assertIn("VERIFIED: all", verify().stdout)
            self.assertIn("VERIFIED: these", verify().stdout)
            self.assertEqual([self.decide(c, repo) for c in (push, pr)], ["allow", "allow"])

            save("more", "")
            self.assertEqual(self.decide(push, repo), "deny")
            # An uncommitted edit does not switch the checks off, and neither does naming the branch from another one.
            pathlib.Path(repo, ".factory.json").write_text("{}")
            self.assertEqual(self.decide(push, repo), "deny")
            git("checkout", ".factory.json")
            git("switch", "-c", "spec/x")
            self.assertEqual(self.decide(pr, repo), "allow")
            self.assertEqual(self.decide(pr + " --head FT-2-x", repo), "deny")
            self.assertEqual(self.decide(pr + " --head=o:FT-2-x", repo), "deny")
            git("switch", "FT-2-x")

            save(".factory.json", '{"verify": ["true"]}')
            self.assertIsNone(self.decide(run, repo))
            self.assertEqual(self.decide(push, repo), "deny")
            verify()
            self.assertEqual(self.decide(push, repo), "ask")
            save(".factory.json", "{}")
            self.assertEqual(self.decide(push, repo), "ask")

    def test_card_moves(self):
        def move(repo, **tool_input):
            event = {"tool_name": "mcp__claude_ai_Atlassian__transitionJiraIssue", "cwd": repo, "tool_input": tool_input}
            out = subprocess.run([sys.executable, "-I", GATE], input=json.dumps(event), text=True,
                                 capture_output=True, check=True).stdout
            return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else None

        with tempfile.TemporaryDirectory() as repo:
            pathlib.Path(repo, ".factory.json").write_text('{"jiraProject": "NZRO"}')
            ok = {"cloudId": "c", "issueIdOrKey": "NZRO-2", "targetStatus": {"name": "QA"}}
            self.assertEqual(move(repo, **ok), "allow")
            self.assertIsNone(move(repo, **{**ok, "issueIdOrKey": "YUGI1-2"}))
            self.assertIsNone(move(repo, **{**ok, "targetStatus": {"name": "Cancelled"}}))
            self.assertIsNone(move(repo, **ok, fields=[{"name": "x", "value": 1}]))

    def test_silent_outside_a_factory_repo(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertIsNone(self.decide("git push -u origin NZRO-2-x", other))


unittest.main()
