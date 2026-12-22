"""Tests for skills/catchup/scripts/catchup.py. Run: python3 -m unittest discover -s tests

Every test that touches git uses a real repo in a temp folder.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "catchup", "scripts", "catchup.py")


def load():
    spec = importlib.util.spec_from_file_location("catchup", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sh(repo, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True, env=env).stdout


def write(repo, path, text):
    full = os.path.join(repo, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(text)


def run(repo, *args):
    """Runs the script the way the skill does. Returns (exit code, stdout, stderr)."""
    p = subprocess.run([sys.executable, "-I", SCRIPT, *args, "--repo", repo], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


SERVER = """import time

def handle(request):
    user = load_user(request)
    return render(user)

def load_user(request):
    return db.get(request.user_id)

def render(user):
    return str(user)
"""

# The same file after an AI session: a cache in process memory and a retry loop.
SERVER_AFTER = """import time

USER_CACHE = {}

def handle(request):
    user = load_user(request)
    return render(user)

def load_user(request):
    if request.user_id in USER_CACHE:
        return USER_CACHE[request.user_id]
    for attempt in range(3):
        try:
            user = db.get(request.user_id)
            break
        except TimeoutError:
            time.sleep(2 ** attempt)
    USER_CACHE[request.user_id] = user
    return user

def render(user):
    return str(user)
"""


def decision(**over):
    d = {
        "title": "Users are cached in process memory",
        "kind": "scalability",
        "asked": "unasked",
        "why": "Every request loaded the user from the database",
        "instead_of": "A shared cache",
        "holds_until": "A second server instance runs, or a user record changes",
        "where": [{"file": "app/server.py", "line": 3, "symbol": "USER_CACHE"}],
    }
    d.update(over)
    return d


class RepoCase(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp(prefix="catchup-test-")
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        sh(self.repo, "init", "-q")
        write(self.repo, "app/server.py", SERVER)
        sh(self.repo, "add", "-A")
        sh(self.repo, "commit", "-q", "-m", "first")

    def session(self):
        """An AI session that changed one file and left it uncommitted."""
        write(self.repo, "app/server.py", SERVER_AFTER)

    def decisions(self, *items):
        path = os.path.join(self.repo, ".catchup", "decisions.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"decisions": list(items)}, fh)

    def ledger(self):
        with open(os.path.join(self.repo, ".catchup", "ledger.json"), encoding="utf-8") as fh:
            return json.load(fh)


class ParseDiff(unittest.TestCase):
    def setUp(self):
        self.mod = load()

    def test_added_lines_carry_their_new_line_numbers_across_hunks(self):
        text = "\n".join([
            "diff --git a/a.py b/a.py",
            "index 111..222 100644",
            "--- a/a.py",
            "+++ b/a.py",
            "@@ -1,2 +1,3 @@",
            " one",
            "+two",
            " three",
            "@@ -10,2 +11,3 @@",
            " ten",
            "-old",
            "+new",
            "+newer",
        ])
        (f,) = self.mod.parse_diff(text)
        self.assertEqual(f["path"], "a.py")
        self.assertEqual(f["added"], [(2, "two"), (12, "new"), (13, "newer")])
        self.assertEqual(f["removed"], 1)

    def test_a_removed_line_that_looks_like_a_file_header_stays_content(self):
        # Removing the SQL comment "-- a/x" produces the diff line "--- a/x".
        text = "\n".join([
            "diff --git a/q.sql b/q.sql",
            "--- a/q.sql",
            "+++ b/q.sql",
            "@@ -1,2 +1,2 @@",
            "--- a/x",
            "+++ b/y",
            " select 1;",
        ])
        (f,) = self.mod.parse_diff(text)
        self.assertEqual(f["path"], "q.sql")
        self.assertEqual(f["added"], [(1, "++ b/y")])
        self.assertEqual(f["removed"], 1)

    def test_new_deleted_and_renamed_files(self):
        text = "\n".join([
            "diff --git a/new.py b/new.py",
            "new file mode 100644",
            "--- /dev/null",
            "+++ b/new.py",
            "@@ -0,0 +1 @@",
            "+x = 1",
            "diff --git a/gone.py b/gone.py",
            "deleted file mode 100644",
            "--- a/gone.py",
            "+++ /dev/null",
            "@@ -1 +0,0 @@",
            "-x = 1",
            "diff --git a/old name.py b/new name.py",
            "similarity index 100%",
            "rename from old name.py",
            "rename to new name.py",
        ])
        new, gone, moved = self.mod.parse_diff(text)
        self.assertEqual((new["path"], new["status"]), ("new.py", "new"))
        self.assertEqual((gone["path"], gone["status"]), ("gone.py", "deleted"))
        self.assertEqual((moved["path"], moved["status"], moved["old_path"]), ("new name.py", "renamed", "old name.py"))


class Classify(unittest.TestCase):
    def setUp(self):
        self.mod = load()

    def test_lockfiles_and_vendored_code_are_noise(self):
        for path in ("package-lock.json", "web/node_modules/x/index.js", "static/app.min.js"):
            self.assertTrue(self.mod.is_noise(path), path)
        for path in ("src/app.py", "package.json", "db/migrations/0001.sql"):
            self.assertFalse(self.mod.is_noise(path), path)

    def test_areas(self):
        cases = {
            "db/migrations/0007_uuid.sql": "data",
            "package.json": "dependencies",
            "Dockerfile": "infra",
            ".github/workflows/ci.yml": "infra",
            "src/auth/test_session.py": "tests",
            "README.md": "docs",
            "src/auth/session.ts": "code",
        }
        for path, want in cases.items():
            self.assertEqual(self.mod.area(path), want, path)

    def test_hints_point_at_added_lines_and_skip_tests(self):
        files = [
            {"path": "src/a.py", "added": [(12, "cache = redis.Redis()"), (13, "x = 1")]},
            {"path": "tests/test_a.py", "added": [(1, "cache = {}")]},
        ]
        hints = self.mod.hints(files)
        self.assertEqual(hints["caching"], [("src/a.py", 12, "cache = redis.Redis()")])

    def test_hints_see_words_inside_snake_case_and_camel_case_names(self):
        files = [{"path": "src/a.py", "added": [(3, "USER_CACHE = {}"), (9, "except TimeoutError:"), (10, "author = 1")]}]
        hints = self.mod.hints(files)
        self.assertEqual(hints["caching"], [("src/a.py", 3, "USER_CACHE = {}")])
        self.assertEqual(hints["failure handling"], [("src/a.py", 9, "except TimeoutError:")])
        self.assertNotIn("security", hints)  # "author" is not "auth"

    def test_hints_mark_algorithm_and_data_structure_choices(self):
        added = [(4, "heapq.heappush(frontier, (cost, node))"), (7, "# O(n log n) instead of O(n^2)"),
                 (9, "seen = set()"), (12, "items.sort(key=score)"), (15, "total = a + b")]
        hints = self.mod.hints([{"path": "solver/route.py", "added": added}])
        self.assertEqual([line for _, line, _ in hints["algorithms"]], [4, 7, 12])


class Diff(RepoCase):
    def test_first_catch_up_shows_uncommitted_and_untracked_work(self):
        self.session()
        write(self.repo, "app/jobs.py", "def run():\n    pass\n")
        code, out, _ = run(self.repo, "diff")
        self.assertEqual(code, 0)
        self.assertIn("app/server.py", out)
        self.assertIn("app/jobs.py", out)
        self.assertIn("app/server.py:3  USER_CACHE = {}", out)  # a caching hint with its line

    def test_it_leaves_the_index_and_the_working_tree_alone(self):
        self.session()
        write(self.repo, "app/jobs.py", "x = 1\n")
        before = sh(self.repo, "status", "--porcelain")
        run(self.repo, "diff")
        self.assertEqual(sh(self.repo, "status", "--porcelain"), before)

    def test_nothing_changed(self):
        code, out, _ = run(self.repo, "diff")
        self.assertEqual(code, 0)
        self.assertIn("NOTHING_CHANGED", out)

    def test_since_reads_from_an_older_commit(self):
        self.session()
        sh(self.repo, "commit", "-q", "-am", "ai session")
        self.assertIn("NOTHING_CHANGED", run(self.repo, "diff")[1])
        code, out, _ = run(self.repo, "diff", "--since", "HEAD~1")
        self.assertEqual(code, 0)
        self.assertIn("USER_CACHE", out)

    def test_noise_is_counted_but_not_shown(self):
        write(self.repo, "package-lock.json", '{"lockfileVersion": 3}\n')
        self.session()
        _, out, _ = run(self.repo, "diff")
        self.assertIn("left out as noise: 1", out)
        self.assertIn("package-lock.json", out)  # named, so a dependency change is not hidden
        self.assertNotIn("lockfileVersion", out)

    def test_a_repo_with_no_commits(self):
        empty = tempfile.mkdtemp(prefix="catchup-test-")
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        sh(empty, "init", "-q")
        write(empty, "main.py", "print('hi')\n")
        code, out, _ = run(empty, "diff")
        self.assertEqual(code, 0)
        self.assertIn("main.py", out)

    def test_outside_a_git_repo_it_says_so(self):
        plain = tempfile.mkdtemp(prefix="catchup-test-")
        self.addCleanup(shutil.rmtree, plain, ignore_errors=True)
        code, _, err = run(plain, "diff")
        self.assertNotEqual(code, 0)
        self.assertIn("not a git repository", err)


class Verify(RepoCase):
    def setUp(self):
        super().setUp()
        self.session()
        run(self.repo, "diff")

    def check(self, *items):
        self.decisions(*items)
        code, out, _ = run(self.repo, "verify")
        return code, out

    def test_a_grounded_decision_passes(self):
        code, out = self.check(decision())
        self.assertEqual(code, 0, out)

    def test_a_symbol_that_is_not_at_the_cited_line_fails_and_says_where_it_is(self):
        code, out = self.check(decision(where=[{"file": "app/server.py", "line": 20, "symbol": "USER_CACHE = {}"}]))
        self.assertEqual(code, 1)
        self.assertIn("USER_CACHE = {}", out)
        self.assertIn("line 3", out)

    def test_a_line_past_the_end_of_the_file_fails(self):
        code, out = self.check(decision(where=[{"file": "app/server.py", "line": 900, "symbol": "USER_CACHE"}]))
        self.assertEqual(code, 1)
        self.assertIn("900", out)

    def test_a_file_that_does_not_exist_fails(self):
        code, out = self.check(decision(where=[{"file": "app/cache.py", "line": 1, "symbol": "USER_CACHE"}]))
        self.assertEqual(code, 1)
        self.assertIn("app/cache.py", out)

    def test_a_decision_that_cites_only_unchanged_lines_fails(self):
        # render() at line 22 exists, but this catch-up did not touch it.
        code, out = self.check(decision(where=[{"file": "app/server.py", "line": 22, "symbol": "def render"}]))
        self.assertEqual(code, 1)
        self.assertIn("changed", out)

    def test_scalability_needs_the_point_where_it_stops_holding(self):
        d = decision()
        del d["holds_until"]
        code, out = self.check(d)
        self.assertEqual(code, 1)
        self.assertIn("holds_until", out)

    def test_an_algorithm_decision_needs_the_input_where_it_stops_holding(self):
        d = decision(kind="algorithm", title="Retries double their wait each time")
        del d["holds_until"]
        code, out = self.check(d)
        self.assertEqual(code, 1)
        self.assertIn("holds_until", out)
        d["holds_until"] = "More than a few attempts: the wait doubles with no cap"
        self.assertEqual(self.check(d)[0], 0)

    def test_a_limit_longer_than_one_sentence_fails(self):
        code, out = self.check(decision(holds_until="x" * 201))
        self.assertEqual(code, 1)
        self.assertIn("200", out)

    def test_asked_must_be_one_of_the_three_words_or_null(self):
        code, out = self.check(decision(asked=True))
        self.assertEqual(code, 1)
        self.assertIn("asked", out)
        self.assertEqual(self.check(decision(asked=None))[0], 0)

    def test_an_unknown_kind_fails(self):
        code, out = self.check(decision(kind="vibes"))
        self.assertEqual(code, 1)
        self.assertIn("kind", out)

    def test_more_than_seven_decisions_fails(self):
        code, out = self.check(*[decision(title=f"Decision {i}") for i in range(8)])
        self.assertEqual(code, 1)
        self.assertIn("7", out)

    def test_verify_before_diff_says_to_run_diff(self):
        os.remove(os.path.join(self.repo, ".catchup", "pending.json"))
        self.decisions(decision())
        code, _, err = run(self.repo, "verify")
        self.assertNotEqual(code, 0)
        self.assertIn("diff", err)


class Record(RepoCase):
    def setUp(self):
        super().setUp()
        self.session()
        run(self.repo, "diff")

    def test_it_prints_the_card_and_keeps_the_ledger(self):
        retry = decision(title="Database reads retry 3 times with backoff", kind="design", asked="named",
                         where=[{"file": "app/server.py", "line": 12, "symbol": "range(3)"}])
        self.decisions(decision(), retry)
        code, out, _ = run(self.repo, "record")
        self.assertEqual(code, 0, out)
        self.assertIn("2 decisions in this catch-up, 1 you didn't ask for", out)
        self.assertIn("Users are cached in process memory", out)
        self.assertIn("Holds until: A second server instance runs, or a user record changes", out)
        self.assertIn("from reading the code, not measured", out)
        self.assertIn("app/server.py:3", out)
        self.assertIn("Not yet understood: 2 of 2", out)
        self.assertEqual([d["id"] for d in self.ledger()], ["D1", "D2"])

    def test_the_means_to_a_goal_the_owner_set_is_tagged_and_not_counted_as_unasked(self):
        self.decisions(decision(asked="means"), decision(title="Second", asked="unasked"))
        _, out, _ = run(self.repo, "record")
        self.assertIn("2 decisions in this catch-up, 1 you didn't ask for", out)
        self.assertIn("[scalability · how it did what you asked]", out)
        self.assertIn("[scalability · not asked]", out)

    def test_the_next_catch_up_starts_after_this_one_even_when_nothing_was_committed(self):
        self.decisions(decision())
        run(self.repo, "record")
        self.assertIn("NOTHING_CHANGED", run(self.repo, "diff")[1])
        write(self.repo, "app/jobs.py", "def run():\n    pass\n")
        _, out, _ = run(self.repo, "diff")
        self.assertIn("app/jobs.py", out)
        self.assertNotIn("USER_CACHE", out)

    def test_work_done_between_diff_and_record_is_kept_for_the_next_catch_up(self):
        self.decisions(decision())
        write(self.repo, "app/jobs.py", "def run():\n    pass\n")  # written after the diff was read
        run(self.repo, "record")
        self.assertIn("app/jobs.py", run(self.repo, "diff")[1])

    def test_a_decision_that_fails_the_check_records_nothing(self):
        self.decisions(decision(where=[{"file": "app/server.py", "line": 22, "symbol": "nope"}]))
        code, _, _ = run(self.repo, "record")
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(os.path.join(self.repo, ".catchup", "ledger.json")))
        self.assertIn("USER_CACHE", run(self.repo, "diff")[1])  # still waiting to be caught up on

    def test_a_catch_up_with_no_decisions_still_moves_on(self):
        self.decisions()
        code, out, _ = run(self.repo, "record")
        self.assertEqual(code, 0)
        self.assertIn("No decisions", out)
        self.assertIn("NOTHING_CHANGED", run(self.repo, "diff")[1])

    def test_its_notes_never_show_up_in_git_status(self):
        self.decisions(decision())
        run(self.repo, "record")
        self.assertNotIn(".catchup", sh(self.repo, "status", "--porcelain"))

    def test_mark_and_status(self):
        self.decisions(decision(), decision(title="Second"))
        run(self.repo, "record")
        code, _, _ = run(self.repo, "mark", "D1", "understood")
        self.assertEqual(code, 0)
        _, out, _ = run(self.repo, "status")
        self.assertIn("Not yet understood: 1 of 2", out)
        self.assertIn("D2", out)
        self.assertNotIn("D1 ", out)

    def test_mark_an_unknown_id_fails(self):
        self.decisions(decision())
        run(self.repo, "record")
        code, _, err = run(self.repo, "mark", "D9", "understood")
        self.assertNotEqual(code, 0)
        self.assertIn("D9", err)


if __name__ == "__main__":
    unittest.main()
