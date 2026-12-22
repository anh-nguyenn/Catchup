<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg" />
    <img src="assets/banner-light.svg" alt="Catchup" width="440" />
  </picture>
</h1>

<p align="center"><b>Understand the code your AI wrote. Catchup lists what it decided for you, and shows you the line.</b></p>

<p align="center">
  <a href="https://anh-nguyenn.github.io/Catchup/"><b>Website: click through a real example</b></a>
  &nbsp;·&nbsp; <a href="#install">Install</a>
  &nbsp;·&nbsp; <a href="#how-it-works">How it works</a>
  &nbsp;·&nbsp; <a href="#what-it-cannot-tell-you">What it cannot tell you</a>
</p>

AI can build a feature faster than you can read it. The code works, but the choices inside it are not yours. That makes it hard to explain, hard to fix, and hard to learn from.

Catchup is a free add-on (a "skill") for AI coding tools such as Claude Code. When your AI has finished changing your code, type `/catchup`. You get a short list of the choices it made, in plain words:

- **what** it chose, and whether you asked for it
- **why**, when a reason is written down
- **what else** it could have done
- **what it costs**, and when it stops working
- **the exact lines** to read, so you can check it yourself

Each choice is a small lesson in how your own project works. Read a few after every session and you keep up with what the AI builds, and you learn the ideas behind it as you go.

## An example

Someone asked their AI for one thing: "make top_players faster". This is what Catchup printed, on the small test project used to build Catchup:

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

In plain words: to make the list faster, the AI now remembers the answer for 30 seconds, so the board can be a little out of date. It changed how the top players are picked, which still reads every player. And it sped up a second function that nobody asked about.

How to read a decision:

| On the card | What it means |
|---|---|
| `how it did what you asked` | You named the goal, and the AI picked this way to reach it. The other tags are `you asked for this` and `not asked`. |
| `Why` | The reason, when one is written down. |
| `Instead of` | What the AI could have done instead. |
| `Effect` | What you or your users will notice. |
| `Holds until` | When the choice stops working, written as something you can check. |
| `file:line  text` | The proof: that text is at that line of your code. `(unchanged)` marks older code the choice relies on, and `(removed)` marks a line that was deleted. |
| `Not yet understood` | How many decisions you have not ticked off yet. |

## Install

```
npx skills add anh-nguyenn/Catchup
```

You need `git` and Python 3.9 or newer, and nothing else. It is tested with Claude Code. It also installs for Cursor, Codex and others, which are not tested yet.

As a Claude Code plugin:

```
/plugin marketplace add anh-nguyenn/Catchup
/plugin install catchup@catchup
```

Installed as a plugin, the command carries the plugin's name: `/catchup:catchup`.

## Use

**1. Ask for a catch-up** when your AI has finished changing your code.

```
/catchup                        # everything since your last catch-up, saved to git or not
/catchup since main             # everything since a branch, a tag or a commit
/catchup since the beginning    # the whole project: best on a small or new one
```

The first time, `/catchup` starts at your last commit. If the AI has already committed its work, use the second form and name where it started.

**2. Ask about anything you do not follow.** Each decision has an id, so you can say "walk me through D2" and the AI explains it using your code.

**3. Say what you understood.** Tell the AI "I understand D1" and it is ticked off. The count of what you have not understood yet carries over to next time.

## What it looks for

| Kind | In plain words |
|---|---|
| design | How the code is split up, where data lives, what happens when something fails |
| algorithm | The method it picked to solve a problem, and the inputs it assumes |
| performance | What makes the code faster or slower, like caching or extra database calls |
| scalability | What breaks with more data, more users or more than one server |
| data | What gets stored, and in what shape |
| dependency | A library, service or tool it added, swapped, removed or moved to a new major version |
| security | Who can do what, what is trusted, what is exposed |
| behavior | What your users will see change |

It works with any programming language.

## How it works

1. **A small program finds what changed.** It compares your project with the last catch-up, including work you have not saved to git yet. It skips noise such as lockfiles, generated files and images.
2. **The AI picks at most 7 decisions.** A decision is a choice that could reasonably have gone another way, where the difference will matter later. Renames, formatting and tests are not decisions. If nothing is worth knowing, the card is empty.
3. **The program checks every decision.** Each one must quote a line that this change really added or removed. If the file, the line or the text is wrong, the decision is refused. The AI has to fix it or drop it before you see anything.
4. **The card says what it did not cover.** On a change too big to read whole, it says how many files were read. When more than 7 decisions matter, it says how many were left out, and you can ask for them.
5. **It remembers what you have understood,** so you always know what is left.

Everything stays on your computer, and Catchup sends nothing anywhere.

<details>
<summary>Details for developers</summary>

- The script never touches your index, your files or your branch. It reads the working tree through a copy of the index.
- It leaves out lockfiles, generated files, images and folders named like build output (`build`, `dist`, `vendor`). Such a folder can hold your own code, so it tells the agent which files it left out by folder name.
- It ignores renames and whitespace, but names the code files where a line changed only its indentation, because in Python or YAML that changes what the code does.
- A quote has to be within 3 lines of the line it cites. When it sits on the cited line, that line itself must have changed.
- Algorithm and scalability decisions must say where they stop holding. The card says such limits come from reading the code, unless the agent marks one as measured, which the skill allows only when the change contains a benchmark.
- A git repo inside your repo (a nested repo or a submodule) is named, and its files are not part of the catch-up.
- State lives in `.catchup/`, which is added to the repo's local git exclude list, so it never shows up in your commits. `.catchup/ledger.json` holds the decisions and what you have understood.
- The only other things it writes are the git objects of a snapshot of your working tree and one git ref, `refs/catchup/baseline`, that marks where the next catch-up starts. A linked git worktree gets its own under `refs/catchup/worktrees/`.

</details>

## What it cannot tell you

- **Whether the AI read the code correctly.** The proof shows that a decision points at a real line that changed. It does not show that the explanation is right.
- **How fast or how big.** Speed and scale limits come from reading the code, not from running it. Test before you rely on one.
- **The same answer every time.** What counts as a decision is the AI's judgment. Two runs on the same change can word things differently.
- **Everything.** It can miss things. In the last trial round (version 0.2.0), on 8 real changes from three open-source projects, separate AI reviewers checked every card. Of 41 decisions, 38 were right, 3 partly right and none wrong. Every card still left out at least one decision the reviewer thought worth knowing (2 major and 13 minor in all).
- **A very large change, in full.** Hundreds of files are read only in part, and the card says how much. Catch up often, while changes are small.

Tested on macOS and Linux. Windows is untested.

## Develop

```
python3 -m unittest discover -s tests
```

The tests run the script against real git repos in temp folders.

## License

MIT
