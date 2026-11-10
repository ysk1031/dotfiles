---
name: worktree-cleanup
disable-model-invocation: true
description: >-
  List the local git worktrees and branches of the current repository that are no longer needed (merged, squash-merged, upstream gone, commit-tidy backups), let the user pick by number, then delete only the picked ones. Local only: never deletes remote branches.
allowed-tools: Bash
argument-hint: "[base-branch: defaults to the remote's default branch] [extra branch names to keep, e.g. qa]"
metadata:
  author: ysk1031
  version: 1.0.0
---

# Worktree Cleanup

Two turns: the first lists candidates and ends, the second deletes what the user picked. Nothing is deleted in the first turn.

Run every `git` and `gh` command alone in its Bash call, with no pipe, `;`, `&&` or `$(...)`: chained, they run inside the sandbox and fail. Use `git -C <path>` instead of `cd`.

## Turn 1: list

1. **Base**: the argument if one was given. Otherwise the branch named on the `ref: refs/heads/<name>` line of `git ls-remote --symref origin HEAD`; if that fails, whichever of main → master → develop exists locally.
2. **Refresh**: `git fetch --prune origin`.
3. **Inventory**:
   - `git worktree list --porcelain` — path, HEAD and branch of every worktree. The first entry is the main worktree.
   - `git branch -vv` — upstream of each local branch; `: gone]` means the remote branch was deleted.
   - `git branch --merged origin/<base>` — branches whose commits are all in the base.
   - `gh pr list --state merged --limit 200 --json number,headRefName` — catches squash and rebase merges, which `--merged` misses. If `gh` fails, say so and continue without it.
   - For each worktree other than the main one: `git -C <path> status --porcelain`.
   - For each branch that has an upstream: `git log <upstream>..<branch> --oneline` (unpushed commits).
4. **Classify** each worktree (with its branch) and each branch not checked out anywhere:

| 判定 | When |
|---|---|
| 残す | the base branch; the branch of the main worktree; the worktree this session runs in; a branch the arguments, the project's `CLAUDE.md` or the project's memory says to keep (e.g. `qa`) |
| 要確認 | uncommitted changes in the worktree; unpushed commits; no upstream and no merged PR (local-only work) |
| 削除候補 | merged into the base; head branch of a merged PR; upstream gone with nothing unpushed; `commit-tidy/backup/*` |

A 要確認 condition wins over a 削除候補 one: a merged branch with uncommitted work in its worktree is 要確認.

5. **Show and end the turn.** One table of 削除候補 and 要確認 rows, numbered from 1, then a one-line count of 残す and why (「残す: main, qa, このセッションの worktree」). Columns: `#`, worktree path (or 「なし」), branch, 判定, 理由 (「PR #245 マージ済み」「upstream 削除済み」「未コミットの変更 3 ファイル」). Then: 「削除する番号を返信してください（例: 1,3,4 / 削除候補ぜんぶ）。要確認の行を消すときは番号を明示してください。」 Call no tool after this.

## Turn 2: delete

Delete only the rows the user named; 「削除候補ぜんぶ」 means every 削除候補 row and no 要確認 row.

- Worktree: `git worktree remove <path>`. Without `--force`; if it refuses because of changes, report it and leave it unless the user named that row and said to force it.
- Branch: `git branch -d <branch>`. Use `-D` only for a branch whose merge you confirmed through `gh` (squash merges fail `-d`) or for a `commit-tidy/backup/*` branch.
- Finish with `git worktree prune`.

Report each row as deleted or skipped with the reason, then the output of `git worktree list` as evidence.
