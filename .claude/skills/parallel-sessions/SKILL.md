---
name: parallel-sessions
description: Register this agent session before changing files, see which other sessions work on what (worktree, branch, ports, staged files), sign off when done, and - if you are the last session to finish - explicitly propose to the owner to merge all open branches (CLAUDE.md §5.8, CT-059). Use at the start of every work session, before touching files another session may be changing, and at the end.
---

# parallel-sessions

Several sessions (Claude Code, Gemini, Cursor, Codex, local models) may work on this repository at
once. They must know about each other, must not step on each other's files, index or ports, and
their work must end up merged. `scripts/sessions.py` keeps a small registry in the shared Git
directory (`.git/claimthinking-sessions/`, one JSON per session, never committed, visible from every
worktree).

## 1. Start

```bash
python3 scripts/sessions.py status                      # who is already working, on what
python3 scripts/sessions.py start --topic "CT-B48 comparison view" \
  --worktree-branch feat/ct-b48-compare --agent "Claude Opus 5.5" --scratch "$SCRATCHPAD"
```

- `--worktree-branch` creates `.claude/worktrees/<slug>` on a new branch from `main` (`--base` to
  start elsewhere, for example from an unmerged branch your work depends on). Work only there.
- The script gives you two ports (app, static demo). Use them for every server you start. Never
  8765: that is the owner's app.
- Starting in a worktree or on a branch a live session already uses is refused. Share only when the
  owner agreed (`--share`), and then stage only your own hunks and never leave anything staged.

## 2. While working

- Run `status` before editing a file another session may be changing (shared docs such as
  `docs/FEATURES.md`, `docs/IDEA_LOG.md`, `AGENTS.md`, the one rule file). Agree with that session first:
  claim feature IDs and sections, say which files you touch.
- Every `status` call also counts as a heartbeat. Commits on your branch and edits in your worktree
  count too. After 90 minutes without any of these a session shows as `stale` (crashed or
  abandoned).

## 3. Finish

```bash
git add <your paths> && git commit …                    # explicit paths only
python3 scripts/sessions.py finish --note "CT-B48 verified and committed"
```

- `finish` warns about uncommitted and staged files in your worktree. Commit your own, unstage what
  is not yours.
- If other sessions are still active, it lists them; the last of them makes the proposal.
- **If it says `YOU ARE THE LAST ACTIVE SESSION`, you MUST explicitly propose to the owner to merge
  all open branches**, in the owner's language, with the facts from the printed plan:
  1. the branches and what each brings (feature IDs), in the proposed order;
  2. branches that are already contained in another one (no merge of their own);
  3. conflicts found by the trial merges, and which files;
  4. branches that are NOT READY (uncommitted or staged work) and sessions with no sign of life;
  5. options with one recommendation (CLAUDE.md §6.2), for example: A) merge in this order now,
     testing after each step (recommended when there are no conflicts); B) first resolve the
     conflicts in X; C) wait for the stale session Y.
- Never merge, push or deploy without the owner's go (CLAUDE.md §5.5, §5.7). After the go, merge
  one branch at a time and run the Python suite (and verify-ui for UI changes) after each step.

`python3 scripts/sessions.py merge-plan` prints the same plan at any time (`--json` for tools).

## What the script cannot know

- A session that never registered is invisible to it. Its branches still appear in the merge
  plan, because it reads Git, not only the registry, and its uncommitted files show as
  UNCLAIMED WORK: they are on no branch, so tell the owner and ask whose they are before merging.
- Trial merges are pairwise. Three branches touching the same file can still conflict, so test
  after every merge.
- Sessions on other machines see the registry only if they share this `.git` directory.
