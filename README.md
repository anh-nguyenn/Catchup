<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg" />
    <img src="assets/banner-light.svg" alt="Catchup" width="440" />
  </picture>
</h1>

<p align="center"><b>Understand the code your AI wrote.</b></p>

<p align="center">
  <a href="https://anh-nguyenn.github.io/Catchup/"><b>Website: click through a real example</b></a>
  &nbsp;·&nbsp; <a href="#install">Install</a>
  &nbsp;·&nbsp; <a href="#use">Use</a>
  &nbsp;·&nbsp; <a href="#what-it-cannot-tell-you">What it cannot tell you</a>
</p>

AI can build a feature faster than you can read it. Catchup is a free add-on for AI coding tools such as Claude Code. After your AI changes your code, type `/catchup`. It lists the choices the AI made for you: what it chose, what else it could have done, what it costs, and the exact line to read.

Each choice is a small lesson in how your own project works.

## Example

Someone asked their AI to "make top_players faster". Catchup found three decisions. This is the first, as printed:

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
```

In plain words: the AI made the list faster by remembering the answer for 30 seconds, so the board can be a little out of date.

- **The tag** under the title says whether you asked for it: `you asked for this`, `how it did what you asked` or `not asked`.
- **Instead of** is what the AI could have done instead.
- **Effect** is what you or your users will notice.
- **Holds until** is when the choice stops working.
- **The last lines are the proof:** that text is at that line of your code.

The [website](https://anh-nguyenn.github.io/Catchup/) has the full card.

## Install

```
npx skills add anh-nguyenn/Catchup
```

You need `git` and Python 3.9 or newer. It is tested with Claude Code. It also installs for Cursor, Codex and others, which are not tested yet.

<details>
<summary>Install as a Claude Code plugin instead</summary>

```
/plugin marketplace add anh-nguyenn/Catchup
/plugin install catchup@catchup
```

The command is then `/catchup:catchup`.

</details>

## Use

```
/catchup                        # what changed since your last catch-up
/catchup since main             # since a branch, a tag or a commit
/catchup since the beginning    # the whole project: best on a small one
```

- The first time, `/catchup` starts at your last commit. If the AI already committed its work, use the second form.
- Say "walk me through D2" and the AI explains that decision in your code.
- Say "I understand D1" to tick it off. Catchup keeps count of what is left.

## What it looks for

Choices about design, algorithms, performance, scalability, data, dependencies, security and behavior. It shows at most 7 per catch-up, and it works with any programming language.

## How it works

1. A small program works out what changed since last time.
2. The AI picks the choices that matter.
3. The program checks each one. It must quote a line that really changed, or it is refused before you see it.

Everything stays on your computer, and Catchup sends nothing anywhere.

## What it cannot tell you

- **Whether the AI read the code correctly.** The check proves the line is real and was changed. It does not prove the explanation is right.
- **Real speed or scale.** Those limits come from reading the code, not from running it.
- **Everything.** In the last trial (version 0.2.0, 8 real changes from three open-source projects), AI reviewers found 38 of 41 decisions right, 3 partly right and none wrong. Every card still missed at least one decision worth knowing.
- **A very large change in full.** The card says how much was read. Catch up often, while changes are small.

Tested on macOS and Linux. Windows is untested.

<details>
<summary>Details for developers</summary>

- The script never touches your index, your files or your branch. It reads the working tree through a copy of the index.
- It leaves out lockfiles, generated files, images and folders named like build output, and names what it left out.
- It ignores renames and whitespace, but names the files where a line changed only its indentation.
- A quote has to be within 3 lines of the line it cites, and at least one quote per decision must be on a line that changed.
- A git repo inside your repo is named, and its files are not part of the catch-up.
- State lives in `.catchup/`, which is added to the repo's local git exclude list. The script also writes a snapshot of your working tree as git objects and one git ref, `refs/catchup/baseline`.
- Run the tests with `python3 -m unittest discover -s tests`.
- Every image is drawn in code by `tools/make_art.py`.

</details>

## License

MIT
