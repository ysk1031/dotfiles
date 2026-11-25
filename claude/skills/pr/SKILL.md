---
name: pr
description: "Create a GitHub Pull Request with auto-generated title and description. Use when user says 'PR作って', 'create PR', 'プルリクエスト', or wants to push and open a pull request. ALSO use whenever you (the agent) are about to open a pull request as the culmination of a task — never run `gh pr create` directly; always route through this skill. When creating a PR autonomously without an interactive user available to confirm, invoke with `--auto` (creates a draft and skips the chat confirmation). ALSO use when rewriting the description of a PR that already exists ('PRの説明を更新して', 'push してPRの説明も更新して', 'PRの説明が古くなっていたら更新して', 'PR本文が古いので直して', `gh pr edit --body`) — route here before inspecting the PR with gh yourself; the same template and body rules apply there. Do NOT use for reviewing existing PRs or merging PRs."
allowed-tools: AskUserQuestion, Bash
argument-hint: "[base-branch to specify target branch] [--ready to create a PR that is ready for review instead of a draft] [--auto for autonomous/non-interactive runs: create as draft and skip chat confirmation]"
metadata:
  author: ysk1031
  version: 3.1.0
---

# Pull Request Creation Skill

Analyze the branch's changes, draft a title and description, get the user's confirmation, then create the PR. Run every phase in the main agent — a subagent's output is collapsed in the UI, so the user would never see the draft.

**Draft by default.** The PR is created as a draft unless `--ready` was given, the user asked for a non-draft PR in words (「ready で」「ドラフトじゃなくて」), or the project's `CLAUDE.md` makes ready the default (Phase 1 step 6).

**`--auto`** (agent-initiated PR with no interactive user): run Phase 1 as usual, skip the Phase 2 confirmation, always create a draft whatever else says ready, and never force push. The GitHub draft is the approval gate the human flips to "Ready for review".

## Phase 1: Analyze (read-only)

Use only read-only commands (`git`, `gh`, `cat`) here. Never create, modify, or delete a file in this phase.

1. **Branch**: `git branch --show-current`. Empty (detached HEAD) → print 「現在detached HEAD状態です。`git checkout -b <branch-name>` でブランチを作成してください。」 and stop.
2. **Base branch**: the argument if one was given; never the "Main branch" value from the system prompt, which can be wrong. Otherwise the branch that `git ls-remote --symref origin HEAD` names on its `ref: refs/heads/<name>` line. Run it alone, with no pipe or `2>/dev/null`: chained, it runs inside the sandbox, which can block the network so the output comes back empty. Do not read the local `refs/remotes/origin/HEAD` instead: it is not updated when the remote's default branch is renamed, and can still name a branch that no longer exists. When the command fails or prints no `ref:` line, fall through to whichever of main → master → develop exists (`git show-ref --verify --quiet refs/heads/<name>`). None found → print 「ベースブランチを特定できませんでした。引数でベースブランチを指定してください。」 and stop.
3. **Diff**: `git log <base>..HEAD --oneline` and `git diff <base>...HEAD --stat`. No commits → 「ベースブランチとの差分コミットがありません。変更をコミットしてから再実行してください。」 and stop. No diff → 「ベースブランチとの差分がありません。」 and stop. Otherwise read `git diff <base>...HEAD`. When the stat shows a very large diff, read per-file diffs for the meaningful source files only and skip generated files (lock files, build output, snapshots). Read past the diff when a section of the body will need it — what calls the function you changed is the usual case, and it is evidence like any other file in the repository.
4. **Unpushed commits**: `git for-each-ref --format='%(upstream:short)' refs/heads/<branch from step 1>`. Empty output means there is no remote tracking branch and every commit will be pushed. Otherwise list the unpushed commits with `git log <that upstream>..HEAD --oneline`. Do not use `@{u}`: it fails with `fatal: no upstream configured` on a branch that was never pushed.
5. **PR template**: if `.github/pull_request_template.md` exists, follow its headings and checklist as written — do not replace them with a structure of your own. Only the repository root's template is the one GitHub uses; ignore template-looking files under monorepo subdirectories.
6. **Project conventions**: read the project's `CLAUDE.md` for PR conventions — a required title prefix (issue number, ticket ID), a default draft state, required sections. Apply what you find in Phase 2.
7. **Language**: check `git log --oneline -10` and `gh pr list --limit 5`, each as its own Bash call — `gh` joined to anything by a pipe, `||`, `;` or `&&` runs inside the sandbox and cannot read its credentials. When `gh` fails, judge from the git log alone. A language the project's `CLAUDE.md` sets (step 6) wins; otherwise mostly Japanese → write in Japanese, mostly English → English. Genuinely undecidable → AskUserQuestion (question 「PR説明文をどちらの言語で作成しますか？」, header "Language", options 日本語 / English), then continue with the information already gathered — do not re-run the analysis.

## Phase 2: Draft and confirm

### Title

Single commit: reuse its message. Multiple: summarize them. Apply any prefix convention found in step 6, and keep the whole title under ~72 characters so GitHub does not truncate it. An identifier that only carries meaning inside the code (a column name, a type, a coined term) needs a short parenthetical gloss so a reviewer who did not write the change can read the title: `feat: add consumed_feedback_boundary (どこまでのフィードバックを反映済みか示す境界)`. When the gloss would overflow the line, define the identifier in the body's first paragraph instead.

### Body

**Write for a reader who was not in the room.** They see the final diff and this text, nothing else, so every sentence must stand on its own for them. That rules out how the change was reached — abandoned approaches, a mid-session change of plan, review rounds, 「当初は〜だったが」「指摘を受けて〜した」 — because none of it answers the only question they have: what changes when this ships. Prior *behaviour* is a different thing — when the diff changes how the code already behaves, describing the before/after is part of describing the diff, and belongs in the body. When you cannot tell which side something falls on, ask whether the diff shows it: the base branch's behaviour is visible there, a rename that happened within the branch is not.

Fill each template section by how well the facts support it: write what the diff and the repository establish, and put 該当なし / N/A where they establish nothing — never a placeholder for someone to come back and fill. Where that blank is something the user could fill (an issue to link, a release note to write), the 該当なし stays and the question goes to them alongside the draft. A checkbox is ticked only by evidence the reviewer can see for themselves, such as a test file or a doc change in the diff; your own recollection of having run something is not that evidence. Everything else stays `[ ]` — a Test Plan among them, since it lists checks nobody has run yet.

In Japanese, write in 常体 (だ・である調), never 丁寧語 — that governs the body you write, not the fixed Japanese strings this skill spells out (the confirmation prompt, the push status), which are used verbatim.

**Polish before showing.** Once the body is drafted, run it through the yomiyasu skill, then the explain-before-shorten skill, and show the result. This applies to a rewritten description as well, and to `--auto`, where no one confirms the draft.

With no PR template in the repository, use:

```markdown
## Summary
[Brief description of what this PR does and why]

## Changes
- [Change 1]
- [Change 2]

## Test Plan
- [ ] [How to verify this change]
```

### Confirmation — display the draft and END THE TURN

Skip this whole step under `--auto` and go to Phase 3. A 「PR作って」 from the user — even one that interrupts other work — asks for the PR to be created, not for this step to be skipped. Only `--auto` skips it.

Confirmation happens through the user's next chat message, never through AskUserQuestion: a dialog after the draft redraws the terminal and hides it. Text is only guaranteed visible as the turn's final message with no tool call after it.

Output as the final response text of the turn:

```
**Base:** <base>
**Draft:** <yes / no>

# <title>

<body — full text, never summarized or truncated>
```

Then the unpushed-commit status — either 「リモートにpushされていないコミットが {count} 件あります:\n{commit list}」 or 「リモートブランチが未設定のため、全コミットがpushされます。」 — then any questions the body left for the user, in the same 常体 as the body, and omitted entirely when there are none. Last:

「この内容でPRを作成してよければ「OK」と返信してください。修正したい場合は修正内容を、中止する場合は「キャンセル」と返信してください。」

**End the turn immediately.** Call no tool after the draft. Then handle the reply: approval → Phase 3; edit request → revise and re-display the full draft, ending the turn again; cancel → print 「PRの作成をキャンセルしました。」 and stop.

## Phase 3: Create the PR

**Push.** Run `git fetch origin`, then:

- Remote branch does not exist, or local is ahead only → `git push -u origin HEAD`
- Local has diverged or is behind (history rewritten by rebase/amend) → under `--auto`, do not force push: print 「リモートブランチと履歴が分岐しているため、自律モードではpushを中止した。手動で確認してほしい。」 and stop. Otherwise ask with AskUserQuestion (question 「リモートブランチとローカルブランチの履歴が分岐しています（rebase/amendなどによる可能性があります）。Force pushしますか？」, header "Push", options: Force push / キャンセル). On approval run `git push --force-with-lease -u origin HEAD` — never `--force`, which overwrites a remote someone else may have updated; on cancel print 「PRの作成をキャンセルしました。」 and stop.

Any other push failure: show the error and stop.

**Create.** Write the body with the Write tool to a file under the scratchpad directory's absolute path, then pass it with `--body-file`. A plain `--body` string mangles markdown line breaks and special characters, and `--body "$(cat <<'EOF' …)"` fails: the command substitution makes the sandbox run `gh`, which then cannot read its own credentials. The body always carries the footer, which keeps the PR's origin traceable.

```markdown
<confirmed body>

---
🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

```bash
gh pr create --base <base from Phase 1> --title "<confirmed title>" --body-file <scratchpad>/pr-body.md [--draft unless the confirmed draft line says no]
```

Keep `gh` at the head of the command and run it alone — no `cd … &&`, no `;`-chained commands — for the same sandbox reason.

Show the PR URL from the output. Under `--auto`, add 「自律作成のためdraftで作成した。レビューして問題なければ GitHub で Ready for review に切り替えてほしい。」 and any questions the body left open — with the confirmation step skipped, this report is the only place the human sees them.

## Rewriting the description of an existing PR

Everything above holds with a few differences — which base to use, why the new body is written before the old one is read, which `gh` command replaces `gh pr create`, and why a fix to a few lines is confirmed with a diff instead of the full body. Read `references/rewriting-a-description.md` before starting one.
