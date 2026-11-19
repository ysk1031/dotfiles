#!/bin/bash
# PostToolUse(Edit|Write|MultiEdit): after a skill, CLAUDE.md or subagent definition is edited,
# tell Claude to offer the trigger check before the commit.
set -uo pipefail

path=$(jq -r '.tool_input.file_path // ""')
case $path in
  */skills/*/SKILL.md | */agents/*.md | */CLAUDE.md) ;;
  *) exit 0 ;;
esac

msg="スキル・CLAUDE.md・subagent の定義（${path}）を編集した。コミット前に「狙ったときに発動するか検証しますか」と1行でユーザーに提案する。文面を整えただけの編集でも提案する。同じセッションで提案済みなら繰り返さない。"
jq -n --arg ctx "$msg" '{hookSpecificOutput: {hookEventName: "PostToolUse", additionalContext: $ctx}}'
