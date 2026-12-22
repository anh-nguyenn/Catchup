# Catchup

**See the decisions an AI made in your code, each one checked against the code it changed.**

You ask an agent to make one function faster. It adds a cache, swaps an algorithm and rewrites a query you never mentioned. The code works, and you now own three decisions you did not make.

Catchup is a skill for coding agents. After a session it reads what changed, picks the few decisions that matter, and gives you a short card: what was decided, why, what it ruled out, where it stops working, and the exact lines to read.

## A catch-up

The owner asked for one thing: "make top_players faster". This is the card (from the test repo used to develop Catchup, with the cited lines shortened):

```
3 decisions in this catch-up, 1 you didn't ask for

1. top_players results are cached in process memory for 30 seconds  [performance · how it did what you asked]  D1
   Why: Every call loaded and ranked all players
   Instead of: Clearing the cache in add_score when a score changes
   Holds until: A score changes: add_score does not clear the cache, so the board is up to 30 seconds stale (from reading the code, not measured)
   board/scores.py:8  _TOP_CACHE = {}

2. top_players picks the top n with heapq.nlargest after loading every player  [algorithm · how it did what you asked]  D2
   Why: No reason given in the code
   Instead of: Letting the database do it with ORDER BY score DESC LIMIT n
   Holds until: The players table is too big to read whole: only the ranking step got cheaper (from reading the code, not measured)
   board/scores.py:17  heapq.nlargest(n, all_players, key=lambda p: p["score"])

3. friends_ranking loads all friends in one IN query  [performance · not asked]  D3
   Why: No reason given in the code
   Instead of: Leaving friends_ranking alone: the owner asked only about top_players
   Holds until: A player has no friends, which makes the SQL "IN ()" (from reading the code, not measured)
   board/store.py:11  WHERE id IN ({marks})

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

## Use

```
/catchup                    # everything since the last catch-up, committed or not
/catchup since main         # everything since a branch, tag or commit
```

Ask about any decision by its id ("walk me through D2"). Tell the agent when you understand one, and it is ticked off. The count of what you have not yet understood carries over between sessions.

## What it looks for

| Kind | What it covers |
|---|---|
| design | What the parts are, what crosses between them, where state lives, how failure is handled |
| algorithm | The algorithm or data structure chosen, its complexity, the inputs it assumes |
| performance | Work added or removed on a hot path: caching, batching, extra queries |
| scalability | What stops working with more data, more users or more than one machine |
| data | Schema, stored formats, migrations |
| dependency | A library or service added, replaced or removed |
| security | Who can do what, what is trusted, what is exposed |
| behavior | What a user or caller sees differently |

It works on any language, because the agent reads the diff and the script only handles git and line numbers.

## How it works

- **A script finds what changed.** It compares your working tree with the last catch-up, including uncommitted and new files, and leaves out lockfiles and build output. It never touches your index, your files or your branch.
- **The agent picks at most 7 decisions.** A decision is a choice a competent engineer could have made another way, where the difference matters later. Renames, formatting and tests are not decisions. A session with nothing worth knowing gets an empty card.
- **The script checks every citation.** Each decision must quote text from a line this catch-up changed. If the file, the line or the text is wrong, the decision is refused and the agent has to fix or drop it.
- **Algorithm, performance and scalability decisions must say where they stop holding**, as something you could check. Unless the diff contains a benchmark, the card says the claim comes from reading the code.
- **A ledger remembers what you have understood**, in `.catchup/ledger.json`.

Everything stays on your machine. `.catchup/` is added to the repo's local git exclude list, so it never shows up in your commits. Catchup sends no telemetry.

## Limits

- The check proves a decision points at real, changed code. It does not prove the agent's reading of that code is right.
- Performance and scale claims come from reading, not from running anything. Treat "holds until" as a place to look, and measure before you rely on it.
- What counts as a decision is the agent's judgment. Two runs on the same diff can word things differently or pick a different kind.
- Tested on macOS and Linux. Windows is untested.

## Develop

```
python3 -m unittest discover -s tests
```

The tests run the script against real git repos in temp folders.

## License

MIT
