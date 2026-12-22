<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg" />
    <img src="assets/banner-light.svg" alt="Catchup" width="440" />
  </picture>
</h1>

<p align="center"><b>See the decisions an AI made in your code, each one checked against the code it changed.</b></p>

<p align="center">
  <a href="https://anh-nguyenn.github.io/Catchup/"><b>Website: try the card and see how to use it</b></a>
  &nbsp;·&nbsp; <a href="#install">Install</a>
  &nbsp;·&nbsp; <a href="#how-it-works">How it works</a>
  &nbsp;·&nbsp; <a href="#limits">Limits</a>
</p>

You ask an agent to make one function faster. It adds a cache, swaps an algorithm and rewrites a query you never mentioned. The code works, and you now own three decisions you did not make.

Catchup is a skill for coding agents. After a session it reads what changed, picks the few decisions that matter, and gives you a short card: what was decided, what it ruled out, what it costs, where it stops working, and the exact lines to read.

## A catch-up

The owner asked for one thing: "make top_players faster". This is the card, as the script printed it on the test repo used to develop Catchup:

```
3 decisions in this catch-up, 1 you didn't ask for

1. top_players results are cached in process memory for 30 seconds
   D1 · performance · how it did what you asked
   Why: The owner asked for top_players to be faster
   Instead of: Clearing the cache in add_score when a score changes
   Effect: The board can be 30 seconds stale after a score changes: add_score does not clear
     the cache
   Holds until: A second server process runs: each one keeps its own copy
   board/scores.py:8  _TOP_CACHE = {}
   board/scores.py:25  (unchanged)  store.save(player)

2. top_players picks the top n with heapq.nlargest after loading every player
   D2 · algorithm · how it did what you asked
   Instead of: Letting the database do it with ORDER BY score DESC LIMIT n
   Holds until: The players table is too big to read whole: only the ranking step got
     cheaper
   board/scores.py:17  heapq.nlargest(n, all_players
   board/scores.py  (removed)  ranked = sorted(players

3. friends_ranking loads all friends in one IN query
   D3 · performance · not asked
   Instead of: Leaving friends_ranking alone: the owner asked only about top_players
   Effect: One query per call instead of one per friend
   Holds until: A player has no friends, which makes the SQL "IN ()"; whether that fails
     depends on board.db, not checked here
   board/store.py:11  WHERE id IN ({marks})
   board/scores.py  (removed)  result.append(store.load(friend_id))

Limits under Holds until and performance effects are from reading the code, not measured.
Not yet understood: 3 of 3 decisions in this repo.
```

## Install

```
npx skills add anh-nguyenn/Catchup
```

Then type `/catchup` in your agent after it has changed your code. It needs `git` and `python3` (3.9 or newer), and nothing else.

As a Claude Code plugin:

```
/plugin marketplace add anh-nguyenn/Catchup
/plugin install catchup@catchup
```

Installed as a plugin, the command carries the plugin's name: `/catchup:catchup`.

## Use

```
/catchup                    # everything since the last catch-up, committed or not
/catchup since main         # everything since a branch, tag or commit
```

The first catch-up in a repo starts at your last commit. If the agent has already committed its work, use the second form and name the commit or branch it started from.

Ask about any decision by its id ("walk me through D2"). Tell the agent when you understand one, and it is ticked off. The count of what you have not yet understood carries over between sessions.

## What it looks for

| Kind | What it covers |
|---|---|
| design | What the parts are, what crosses between them, where state lives, how failure is handled |
| algorithm | The algorithm or data structure chosen, its complexity, the inputs it assumes |
| performance | Work added or removed on a hot path: caching, batching, copying, extra queries |
| scalability | What stops working with more data, more users or more than one machine |
| data | Schema, stored formats, migrations |
| dependency | A library or service added, replaced or removed |
| security | Who can do what, what is trusted, what is exposed |
| behavior | What a user or caller sees differently |

It works on any language, because the agent reads the diff and the script only handles git and line numbers.

## How it works

- **A script finds what changed.** It compares your working tree with the last catch-up, including uncommitted and new files. It leaves out lockfiles, generated files, images and folders named like build output (`build`, `dist`, `vendor`), and it tells the agent which files it left out by folder name, since such a folder can hold your own code. It ignores renames and whitespace, but names the code files where a line changed only its indentation, because in Python or YAML that changes what the code does. It never touches your index, your files or your branch.
- **The agent picks at most 7 decisions.** A decision is a choice a competent engineer could have made another way, where the difference matters later. Renames, formatting and tests are not decisions. A session with nothing worth knowing gets an empty card.
- **The script checks every citation.** Each decision must quote text from a line this catch-up added or removed. The quoted text has to be within 3 lines of the line it cites, and when it sits on the cited line, that line itself must have changed. If the file, the line or the text is wrong, the decision is refused and the agent has to fix or drop it.
- **Algorithm and scalability decisions must say where they stop holding,** as something you could check. The card says such limits come from reading the code, unless the agent marks one as measured, which the skill allows only when the diff contains a benchmark.
- **The card says what it did not cover.** On a range too big to read whole, it prints how many of the changed files were read. When more than 7 decisions clear the bar, it prints how many were left out, and you can ask for them.
- **A ledger remembers what you have understood,** in `.catchup/ledger.json`.

Everything stays on your machine. `.catchup/` is added to the repo's local git exclude list, so it never shows up in your commits. The only other things the script writes are the git objects of a snapshot of your working tree and a private git ref, `refs/worktree/catchup/baseline`, that marks where the next catch-up starts. Each git worktree has its own. Catchup sends no telemetry.

## Limits

- The check proves a decision points at real, changed code. It does not prove the agent's reading of that code is right.
- Performance and scale claims come from reading, not from running anything. Treat "holds until" as a place to look, and measure before you rely on it.
- What counts as a decision is the agent's judgment. Two runs on the same diff can word things differently or pick a different kind.
- It can miss things. In the last trial round, on 8 real commit ranges from three open-source projects, separate AI reviewers checked every card: of 42 decisions, 37 were right, 5 partly right and none wrong, and every card left out at least one decision the reviewer thought the owner should know (2 major and 12 minor in all).
- A range of hundreds of files is read in part. Catch up after each session, when the range is small.
- Tested on macOS and Linux. Windows is untested.

## Develop

```
python3 -m unittest discover -s tests
```

The tests run the script against real git repos in temp folders.

## License

MIT
