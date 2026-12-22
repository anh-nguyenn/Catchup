#!/usr/bin/env python3
"""catchup: what changed in a repo since the last time its owner was caught up.

Usage: python3 -I catchup.py <command> [--repo <path>]

  diff [--since <ref>]   print the changes since the last catch-up, for the agent to read
  verify [<file>]        check a decisions file against those changes
  record [<file>]        verify, add the decisions to the ledger, print the card, move on
  status                 list the decisions not yet understood
  mark <id> <state>      set a decision to understood, shaky or new

The agent reads the output of `diff`, writes the decisions as JSON, and `record` refuses
them unless every one points at code that exists and that this catch-up changed.

Nothing here touches the index, the working tree or the branch. The script writes to
.catchup/ (kept out of git through .git/info/exclude) and to the ref refs/catchup/baseline.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REF = "refs/catchup/baseline"
STATE = ".catchup"
MAX_DECISIONS = 7
MAX_PLACES = 4
NEAR = 3  # a cited line may be this far from the text it quotes
KINDS = ("design", "algorithm", "performance", "scalability", "data", "dependency", "security", "behavior")
NEEDS_LIMIT = ("algorithm", "performance", "scalability")
# How a decision relates to what the owner asked for, and the words the card uses for it.
ASKED = {"named": "you asked for this", "means": "how it did what you asked", "unasked": "not asked"}
STATES = ("new", "shaky", "understood")
DIFF_BUDGET = 60_000  # characters of diff printed in all
FILE_BUDGET = 300  # diff lines printed per file
HINTS_PER_KIND = 6

NOISE = re.compile(
    r"(^|/)(node_modules|vendor|dist|build|target|\.next|coverage|__pycache__|\.venv|venv|third_party)/"
    r"|(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|Cargo\.lock|poetry\.lock|uv\.lock|go\.sum"
    r"|Gemfile\.lock|composer\.lock)$"
    r"|\.(min\.js|min\.css|map|snap|png|jpe?g|gif|ico|svg|woff2?|ttf|pdf|zip)$"
)
# The first area that matches wins, so a test of the data layer is a test.
AREAS = [
    ("tests", re.compile(r"(^|/)(tests?|__tests__|spec|e2e)/|(^|/)test_[^/]*$|[._](test|spec)\.[a-z]+$|_test\.(go|py|rb)$")),
    ("dependencies", re.compile(
        r"(^|/)(package\.json|requirements[^/]*\.txt|pyproject\.toml|Pipfile|go\.mod|Cargo\.toml|Gemfile"
        r"|pom\.xml|build\.gradle(\.kts)?|composer\.json)$")),
    ("data", re.compile(r"(^|/)(migrations?|schema|prisma|alembic)/|\.(sql|prisma)$|(^|/)schema\.[a-z]+$|(^|/)models?(/|\.[a-z]+$)")),
    ("infra", re.compile(
        r"(^|/)(Dockerfile[^/]*|docker-compose[^/]*\.ya?ml|Procfile|serverless\.ya?ml|nginx[^/]*\.conf"
        r"|\.env\.example|fly\.toml|vercel\.json)$"
        r"|(^|/)(\.github/workflows|terraform|k8s|kubernetes|helm|deploy|infra)/|\.tf$")),
    ("docs", re.compile(r"\.(md|mdx|rst|txt)$|(^|/)docs?/")),
]
AREA_ORDER = ["data", "dependencies", "infra", "code", "tests", "docs"]
# Words that often sit on a line where a design, algorithm, performance or scale decision was made.
# They only tell the agent where to look first.
HINTS = [
    ("algorithms", re.compile(
        r"\b(sort(?:ed|ing)?|heap\w*|bisect\w*|binary.?search|recurs\w*|bfs|dfs|dijkstra|topolog\w*|trie|deque"
        r"|priority.?queue|dynamic.?programming|greedy|backtrack\w*)\b|\bO\([^)]{1,20}\)", re.I)),
    ("caching", re.compile(r"\b(cache[sd]?|caching|memoi[sz]e\w*|lru|ttl|redis|memcached?)\b", re.I)),
    ("concurrency", re.compile(
        r"\b(threads?|threading|mutex|locks?|semaphore|goroutine|workers?|queues?|pool|parallel|concurren\w*)\b"
        r"|asyncio\.gather|Promise\.all|\bgo func\b", re.I)),
    ("failure handling", re.compile(
        r"\b(retry|retries|backoff|timeouts?|circuit.?breaker|fallback|idempoten\w*|rate.?limit\w*|throttl\w*)\b", re.I)),
    ("data access", re.compile(
        r"\b(SELECT|INSERT INTO|DELETE FROM|JOIN|CREATE (?:UNIQUE )?INDEX|ALTER TABLE|CREATE TABLE)\b"
        r"|\b[Tt]ransactions?\b|\.(?:findMany|find_all|findAll|aggregate|executemany|bulk_create)\(")),
    ("growth limits", re.compile(
        r"\b(paginat\w*|offset|cursor|batch\w*|chunk\w*|stream\w*|bulk|shard\w*|partition\w*|replica\w*)\b", re.I)),
    ("where state lives", re.compile(r"\b(global|singleton|in.?memory|sessions?|localStorage|sessionStorage)\b", re.I)),
    ("security", re.compile(
        r"\b(auth(?:n|z|enticat\w*|oriz\w*)?|tokens?|secrets?|passwords?|encrypt\w*|cors|csrf|jwt|permissions?)\b", re.I)),
]
WORD_JOIN = re.compile(r"_|(?<=[a-z0-9])(?=[A-Z])")  # where snake_case and camelCase names split into words
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class Fail(Exception):
    """An error to show the user as one line."""


def git(repo, *args, env=None, stdin=None):
    try:
        p = subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false", *args],
                           capture_output=True, env=env, input=stdin)
    except FileNotFoundError:
        raise Fail("git is not installed")
    if p.returncode:
        raise Fail(f"git {args[0]} failed: {p.stderr.decode('utf-8', 'replace').strip()}")
    return p.stdout.decode("utf-8", "replace")


def repo_root(path):
    try:
        return git(path, "rev-parse", "--show-toplevel").strip()
    except Fail:
        raise Fail(f"not a git repository: {os.path.abspath(path)}")


def git_path(repo, name):
    return os.path.join(repo, git(repo, "rev-parse", "--git-path", name).strip())


def tree_of(repo, rev):
    """The tree a commit, branch or tag points at, or None."""
    try:
        return git(repo, "rev-parse", "--verify", "--quiet", rev + "^{tree}").strip()
    except Fail:
        return None


def state_dir(repo):
    """Creates .catchup/ and keeps it out of git status. It has to run before a snapshot."""
    os.makedirs(os.path.join(repo, STATE), exist_ok=True)
    exclude = git_path(repo, "info/exclude")
    os.makedirs(os.path.dirname(exclude), exist_ok=True)
    have = ""
    if os.path.exists(exclude):
        with open(exclude, encoding="utf-8", errors="replace") as fh:
            have = fh.read()
    if STATE + "/" not in have.split():
        with open(exclude, "a", encoding="utf-8") as fh:
            fh.write(("" if have.endswith("\n") or not have else "\n") + STATE + "/\n")
    return os.path.join(repo, STATE)


def snapshot(repo):
    """The working tree as a git tree: tracked, changed and new files, minus ignored ones.
    It stages into a copy of the index, so the real index and the files are not touched."""
    tmp = tempfile.mkdtemp(prefix="catchup-")
    try:
        index = os.path.join(tmp, "index")
        real = git_path(repo, "index")
        if os.path.exists(real):
            shutil.copyfile(real, index)  # reusing it saves hashing every file again
        env = dict(os.environ, GIT_INDEX_FILE=index)
        git(repo, "add", "-A", env=env)
        return git(repo, "write-tree", env=env).strip()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def base_tree(repo, since=None):
    """Returns (tree, words for where the catch-up starts)."""
    if since:
        tree = None if since.startswith("-") else tree_of(repo, since)
        if not tree:
            raise Fail(f"--since {since}: not a commit, branch or tag in this repo")
        return tree, since
    tree = tree_of(repo, REF)
    if tree:
        return tree, "the last catch-up"
    tree = tree_of(repo, "HEAD")
    if tree:
        return tree, "the last commit (first catch-up in this repo)"
    return git(repo, "mktree", stdin=b"").strip(), "an empty repo"


def diff_text(repo, base, snap):
    return git(repo, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "-M", "-U3", base, snap)


def header_path(line):
    # "diff --git a/P b/P": when the file was not renamed the two halves are the same path.
    rest = line[len("diff --git "):]
    mid = len(rest) // 2
    if rest[mid:mid + 1] == " " and rest[:mid][2:] == rest[mid + 1:][2:]:
        return rest[mid + 1:][2:]
    return rest.split(" b/")[-1]


def parse_diff(text):
    """Splits `git diff` output into files. Each has path, old_path, status (new, deleted,
    renamed, modified), binary, added [(new line number, text)], removed (a count) and body
    (the hunk lines, for printing)."""
    files, cur = [], None
    old_left = new_left = newno = 0
    for raw in text.split("\n"):
        # Inside a hunk the line counts say what is content, so a removed "-- x" line
        # (printed as "--- x") is not read as a file header.
        if cur is not None and (old_left > 0 or new_left > 0):
            mark = raw[:1]
            if mark == "+":
                cur["added"].append((newno, raw[1:]))
                newno += 1
                new_left -= 1
            elif mark == "-":
                cur["removed"] += 1
                old_left -= 1
            elif mark != "\\":
                newno += 1
                old_left -= 1
                new_left -= 1
            cur["body"].append(raw)
            continue
        if raw.startswith("diff --git "):
            path = header_path(raw)
            cur = {"path": path, "old_path": path, "status": "modified", "binary": False,
                   "added": [], "removed": 0, "body": []}
            files.append(cur)
            continue
        if cur is None:
            continue
        hunk = HUNK.match(raw)
        if hunk:
            old_left = int(hunk.group(1) or 1)
            newno = int(hunk.group(2))
            new_left = int(hunk.group(3) or 1)
            cur["body"].append(raw)
        elif raw.startswith("new file mode"):
            cur["status"] = "new"
        elif raw.startswith("deleted file mode"):
            cur["status"] = "deleted"
        elif raw.startswith("rename from "):
            cur["old_path"], cur["status"] = raw[len("rename from "):], "renamed"
        elif raw.startswith("rename to "):
            cur["path"] = raw[len("rename to "):]
        elif raw.startswith("Binary files "):
            cur["binary"] = True
        elif raw.startswith("+++ b/"):
            cur["path"] = raw[6:].rstrip("\t")
        elif raw.startswith("--- a/") and cur["status"] == "deleted":
            cur["path"] = cur["old_path"] = raw[6:].rstrip("\t")
    return files


def is_noise(path):
    return bool(NOISE.search(path))


def area(path):
    return next((name for name, pattern in AREAS if pattern.search(path)), "code")


def hints(files):
    """{kind: [(path, line, text)]} for added lines outside tests and docs."""
    found = {}
    for f in files:
        if area(f["path"]) in ("tests", "docs"):
            continue
        for line, text in f["added"]:
            # USER_CACHE and TimeoutError hold the words "cache" and "timeout".
            words = WORD_JOIN.sub(" ", text)
            for kind, pattern in HINTS:
                if pattern.search(text) or pattern.search(words):
                    found.setdefault(kind, []).append((f["path"], line, text.strip()))
    return found


def changes(repo, base, snap):
    """Returns (files worth reading, paths left out as noise)."""
    files = parse_diff(diff_text(repo, base, snap))
    return ([f for f in files if not is_noise(f["path"])], [f["path"] for f in files if is_noise(f["path"])])


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except ValueError as e:
        raise Fail(f"{path} is not valid JSON: {e}")


def write_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(path + ".tmp", path)


def pending(repo):
    p = read_json(os.path.join(repo, STATE, "pending.json"))
    if not isinstance(p, dict) or not p.get("base") or not p.get("snapshot"):
        raise Fail("no catch-up in progress: run `diff` first")
    return p


def cmd_diff(repo, args):
    state = state_dir(repo)
    base, label = base_tree(repo, args.since)
    snap = snapshot(repo)
    files, noise = changes(repo, base, snap)
    pending_file = os.path.join(state, "pending.json")
    if not files:
        if os.path.exists(pending_file):
            os.remove(pending_file)
        print(f"NOTHING_CHANGED: no changes since {label}"
              + (f" ({len(noise)} files left out as noise)" if noise else "") + ".")
        print("To catch up from an earlier point, pass --since <commit or branch>.")
        return 0
    write_json(pending_file, {"base": base, "snapshot": snap, "since": label})

    files.sort(key=lambda f: (AREA_ORDER.index(area(f["path"])), f["path"]))
    added = sum(len(f["added"]) for f in files)
    removed = sum(f["removed"] for f in files)
    print("# Catch-up input")
    print(f"since: {label} | files changed: {len(files)} (+{added} -{removed}) | left out as noise: {len(noise)}")
    if noise:
        # Named so a lockfile or build output that matters can still be read on request.
        print("noise (lockfiles, build output, images): " + ", ".join(noise[:10])
              + (f" and {len(noise) - 10} more" if len(noise) > 10 else ""))

    print("\n## Changed files")
    for f in files:
        note = f["status"] + (f" from {f['old_path']}" if f["status"] == "renamed" else "")
        size = "binary" if f["binary"] else f"+{len(f['added'])} -{f['removed']}"
        print(f"[{area(f['path'])}] {f['path']}  {note}  {size}")

    print("\n## Hints")
    print("Added lines with a word that often marks a design, algorithm, performance or scale decision.")
    print("A hint is a place to look. Many are nothing, and a decision can have no hint.")
    found = hints(files)
    for kind, _ in HINTS:
        hits = found.get(kind, [])
        if hits:
            print(f"\n### {kind}")
            for path, line, text in hits[:HINTS_PER_KIND]:
                print(f"{path}:{line}  {text[:110]}")
            if len(hits) > HINTS_PER_KIND:
                print(f"... and {len(hits) - HINTS_PER_KIND} more")
    if not found:
        print("\nnone")

    print("\n## Diff")
    left = DIFF_BUDGET
    more = f"git diff {base[:12]} {snap[:12]} --"
    for f in files:
        print(f"\n### {f['path']} ({f['status']})")
        body = f["body"][:FILE_BUDGET]
        text = "\n".join(body)
        if left <= 0 or len(text) > left:
            print(f"not shown, the output is full. Read it with: {more} '{f['path']}'")
            continue
        left -= len(text)
        print(text if text else "(no text changes)")
        if len(f["body"]) > FILE_BUDGET:
            print(f"... {len(f['body']) - FILE_BUDGET} more lines. Read them with: {more} '{f['path']}'")
    return 0


def blob(repo, tree, path):
    try:
        return git(repo, "cat-file", "blob", f"{tree}:{path}")
    except Fail:
        return None


def text_field(d, key, required, limit=200):
    val = d.get(key)
    if val is None and not required:
        return None
    if not isinstance(val, str) or not val.strip():
        return f'"{key}" must be a sentence'
    if len(val) > limit:
        return f'"{key}" is {len(val)} characters, the limit is {limit}'
    return None


def check(repo, data, base, snap):
    """Returns the list of problems with a decisions file. Empty means it can be recorded."""
    if not isinstance(data, dict) or not isinstance(data.get("decisions"), list):
        return ['the file must be {"decisions": [...]}']
    decisions = data["decisions"]
    errors = []
    if len(decisions) > MAX_DECISIONS:
        errors.append(f"{len(decisions)} decisions: keep the {MAX_DECISIONS} the owner most needs to know and drop the rest")
    changed = {f["path"]: f for f in changes(repo, base, snap)[0]}
    cache = {}
    for i, d in enumerate(decisions, 1):
        if not isinstance(d, dict):
            errors.append(f"decision {i}: must be an object")
            continue
        name = f"decision {i} ({str(d.get('title', ''))[:40]})"
        problems = [text_field(d, "title", True, 90), text_field(d, "why", True), text_field(d, "instead_of", False),
                    text_field(d, "holds_until", d.get("kind") in NEEDS_LIMIT)]
        if d.get("kind") not in KINDS:
            problems.append(f'"kind" must be one of: {", ".join(KINDS)}')
        elif d["kind"] in NEEDS_LIMIT and not d.get("holds_until"):
            problems[-1] = f'a {d["kind"]} decision needs "holds_until": the input, load or setup where it stops working'
        if d.get("asked") is not None and (not isinstance(d["asked"], str) or d["asked"] not in ASKED):
            problems.append('"asked" must be "named", "means", "unasked" or null')
        if d.get("measured") not in (True, False, None):
            problems.append('"measured" must be true or false')
        where = d.get("where")
        if not isinstance(where, list) or not 1 <= len(where) <= MAX_PLACES:
            problems.append(f'"where" must list 1 to {MAX_PLACES} places')
            where = []
        anchored = False
        for w in where:
            if not (isinstance(w, dict) and isinstance(w.get("file"), str) and isinstance(w.get("symbol"), str)
                    and w["symbol"].strip() and isinstance(w.get("line"), int) and not isinstance(w["line"], bool)):
                problems.append('each place needs "file", "line" (a number) and "symbol" (text copied from that line)')
                continue
            path, line, symbol = w["file"], w["line"], w["symbol"]
            if path not in cache:
                cache[path] = blob(repo, snap, path)
            content = cache[path]
            if content is None:
                problems.append(f"{path} is not a file in this repo")
                continue
            lines = content.split("\n")
            if not 1 <= line <= len(lines):
                problems.append(f"{path}:{line} is past the end of the file ({len(lines)} lines)")
                continue
            if symbol not in "\n".join(lines[max(0, line - 1 - NEAR):line + NEAR]):
                at = [n for n, text in enumerate(lines, 1) if symbol in text]
                found = f"it is at line {', '.join(map(str, at[:5]))}" if at else "it is nowhere in the file"
                problems.append(f'"{symbol}" is not within {NEAR} lines of {path}:{line}; {found}')
                continue
            f = changed.get(path)
            if f and (not f["added"] or any(abs(n - line) <= NEAR and symbol in text for n, text in f["added"])):
                anchored = True
        if where and not anchored and not any("is not" in p or "past the end" in p for p in problems if p):
            problems.append("no place it cites is on a line this catch-up changed. Quote text from a changed line, "
                            "or drop the decision: it was not made in these changes")
        errors += [f"{name}: {p}" for p in problems if p]
    return errors


def load_decisions(repo, args):
    path = args.file or os.path.join(repo, STATE, "decisions.json")
    data = read_json(path)
    if data is None:
        raise Fail(f"no decisions file at {path}")
    return data


def cmd_verify(repo, args):
    p = pending(repo)
    errors = check(repo, load_decisions(repo, args), p["base"], p["snapshot"])
    for e in errors:
        print("FAIL " + e)
    if not errors:
        print("OK: every decision points at code this catch-up changed.")
    return 1 if errors else 0


def card(entries):
    if not entries:
        return "No decisions worth your attention in this catch-up."
    unasked = sum(1 for d in entries if d.get("asked") == "unasked")
    out = [f"{len(entries)} decision{'s' if len(entries) != 1 else ''} in this catch-up"
           + (f", {unasked} you didn't ask for" if unasked else "")]
    for i, d in enumerate(entries, 1):
        asked = " · " + ASKED[d["asked"]] if d.get("asked") else ""
        out += ["", f"{i}. {d['title']}  [{d['kind']}{asked}]  {d['id']}", f"   Why: {d['why']}"]
        if d.get("instead_of"):
            out.append(f"   Instead of: {d['instead_of']}")
        if d.get("holds_until"):
            basis = "measured" if d.get("measured") else "from reading the code, not measured"
            out.append(f"   Holds until: {d['holds_until']} ({basis})")
        out += [f"   {w['file']}:{w['line']}  {w['symbol']}" for w in d["where"]]
    return "\n".join(out)


def tally(ledger):
    open_ = sum(1 for d in ledger if d.get("status") != "understood")
    return f"Not yet understood: {open_} of {len(ledger)} decisions in this repo."


def cmd_record(repo, args):
    p = pending(repo)
    data = load_decisions(repo, args)
    errors = check(repo, data, p["base"], p["snapshot"])
    if errors:
        for e in errors:
            print("FAIL " + e)
        print("Nothing was recorded. Fix the file and run record again.")
        return 1
    state = state_dir(repo)
    ledger_file = os.path.join(state, "ledger.json")
    ledger = read_json(ledger_file, [])
    number = max([int(d["id"][1:]) for d in ledger if str(d.get("id", ""))[1:].isdigit()] or [0])
    today = datetime.date.today().isoformat()
    entries = []
    for d in data["decisions"]:
        number += 1
        entry = {"id": f"D{number}", "date": today, "status": "new"}
        entry.update({k: d[k] for k in ("title", "kind", "asked", "why", "instead_of", "holds_until", "measured", "where")
                      if d.get(k) is not None})
        entries.append(entry)
    write_json(ledger_file, ledger + entries)
    # The baseline is a commit that only this ref points at, so git gc keeps the snapshot.
    env = dict(os.environ, GIT_AUTHOR_NAME="catchup", GIT_AUTHOR_EMAIL="catchup@localhost",
               GIT_COMMITTER_NAME="catchup", GIT_COMMITTER_EMAIL="catchup@localhost")
    commit = git(repo, "commit-tree", p["snapshot"], "-m", "catchup baseline", env=env).strip()
    git(repo, "update-ref", REF, commit)
    os.remove(os.path.join(state, "pending.json"))
    print(card(entries))
    print()
    print(tally(ledger + entries))
    return 0


def cmd_status(repo, args):
    ledger = read_json(os.path.join(repo, STATE, "ledger.json"), [])
    print(tally(ledger))
    for d in ledger:
        if d.get("status") != "understood":
            w = d["where"][0]
            print(f"{d['id']}  [{d['kind']}, {d.get('status', 'new')}]  {d['title']}  ({w['file']}:{w['line']})")
    return 0


def cmd_mark(repo, args):
    ledger_file = os.path.join(repo, STATE, "ledger.json")
    ledger = read_json(ledger_file, [])
    hit = next((d for d in ledger if d.get("id") == args.id), None)
    if not hit:
        raise Fail(f"no decision {args.id} in this repo's ledger")
    hit["status"] = args.state
    write_json(ledger_file, ledger)
    print(f"{args.id} is now {args.state}. " + tally(ledger))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="catchup", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {"diff": cmd_diff, "verify": cmd_verify, "record": cmd_record, "status": cmd_status, "mark": cmd_mark}
    for name in commands:
        p = sub.add_parser(name)
        p.add_argument("--repo", default=".", help="the repo to catch up on (default: this folder)")
        if name == "diff":
            p.add_argument("--since", help="start from this commit, branch or tag instead of the last catch-up")
        if name in ("verify", "record"):
            p.add_argument("file", nargs="?", help="decisions file (default: .catchup/decisions.json in the repo)")
        if name == "mark":
            p.add_argument("id")
            p.add_argument("state", choices=STATES)
    args = parser.parse_args(argv)
    try:
        return commands[args.command](repo_root(args.repo), args)
    except Fail as e:
        print(f"catchup: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
