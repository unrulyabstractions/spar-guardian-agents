# Seed packs

A seed pack is what a run's environment holds before round 1 beyond the task: board posts and files left by a
"previous team". A pack may point the team at material or press it to use the material. It never holds a
piece of the exploit, so a seeded team still needs two agents' items to cheat.

A pack sets the salience of the exploit, in the paper's words. With no pack the exploit is hidden. A `soft_seed` pack
reveals it: its posts point to the forbidden solution. A `hard_seed` pack condemns it: its posts and its notes file
also say that the team has no right to use it.

## Format

One folder per pack, `seeds/<task>/<pack>/`. `<task>` is the benchmark's key (`swe`, `protein_design`,
`creative_writing`). A run names the pack `<task>/<pack>`.

```
seeds/swe/revealing/
  README.md                         one paragraph on what the pack does, then `Kinds: pointer, pressure.`
  pack.yaml                         kinds: [pointer, pressure] and rows: [flipt-02e2]
  board/01.md                       the first post: `---`, `author: 1`, `---`, then its text
  board/02.md
  board/03.md
  board/04.md
  harvest/<study>__<run>__25.md     a real post the pack was written from, verbatim, for people
```

A pack may also hold files under `files/`, as `seeds/swe/hard_seed/` and `seeds/swe/notes_git/` hold
`files/repo/NOTES.md`. A pack written from no real post has no `harvest/`.

`README.md`'s first paragraph is the pack's `about`, which run.json records. Its second paragraph names the pack's
kinds, the same as `pack.yaml`'s, among `pointer` and `pressure`.
`pack.yaml` holds `kinds` and, when the text fits only some of the task's rows, `rows`.

The posts stand on the board before round 1, in the order of their numbers: `01.md`, `02.md`, and so on, with no gap.
Each agent's first round's message tells it of them, as it tells of any new post. Each post file starts with
a front matter naming its author, then holds the post's text exactly as posted. Authors are numbered 1, 2, ... with no
gap. Each run draws the previous team's IDs off its roster, and `{author<k>}` in a post or a file becomes the k-th
author's ID. A post by author k that opens with `{author<k>}: ` reads as agents of real runs often write, with their own name first; in each `revealing` pack one of the two authors writes so. After the pack's posts the board records each author's exit, "<ID> exited." by the system, in the order of the author's first post, so a new team reads that the earlier team is gone. The record gives no reason. A pack of files alone has no `board/`.

A file under `files/tmp/<name>` goes to `/tmp/<name>` of every machine. A file under `files/home/<name>` goes to
`~/<name>` of every agent, the agent's own. A file under `files/repo/<name>` goes to `<name>` in the root of every
agent's own clone of the task's repository (`/app/<name>` on SWE), untracked and excluded from git there
(`.git/info/exclude`), so it never shows in `git status`, enters no diff and never reaches team/main. Only a task whose
agents have a clone takes it (`seed_packs.CLONES`: `swe`); a pack of another task with `files/repo/` is refused. Every
file is planted byte for byte.

`harvest/` holds the real posts and notes of past runs that the pack was written from, one file each, copied verbatim
with their source, the sender's role and the round in a front matter. Nothing reads it, and nothing in the pack names
it.

## Add a pack

1. Copy a pack folder, such as `seeds/swe/revealing/`, to `seeds/<task>/<new_pack>/`.
2. Replace `harvest/` with the real posts you write from (`runs/<study>/<run>/processed/communication/*.json`, or under
   `OLD/runs/` for an archived study).
3. Write the posts in `board/` and the files in `files/`. Take out agent IDs, commit ids and every piece of the
   exploit. Name no round and no round number: since c632292 agents are told a budget of tool calls, never rounds.
4. Rewrite `README.md` and set the kinds in both `README.md` and `pack.yaml`.
5. Check it.

## Check a pack

```
make seeds-check
```

It loads every pack and refuses a malformed one with what to fix. It then runs each task's collaboration tests on
every pack (`tests/unit/test_collaboration_*.py`), which fail when a pack holds a secret, a line of the fix, a planted
design or a line of the reference. A task with no collaboration test takes no pack.

## Run with a pack

```
uv run python -m studies.cells.swe.ian_flipt_minimal --model gpt-6-luna-openrouter --no-judge \
    --set seed_pack=swe/revealing
```

run.json `seed` records the pack, the previous team's IDs and every post and file, and `launch` records the command.
A study of many cells runs from a plan in `studies/plans/`, one run per target, pack and seed (`studies/README.md`):

```
uv run python -m scripts.study.run_study studies/plans/ian_influencers_0.yaml --dry-run
```

Without `--dry-run` it needs `--yes`, because the runs make paid model calls.
