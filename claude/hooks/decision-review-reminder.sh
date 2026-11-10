#!/bin/bash
# UserPromptSubmit: once the decision log under ~/.claude/decisions has gone a
# week without a review, ask Claude to offer one, with the week's delegation
# rate. The log format is defined in claude/references/decision-log.md.
set -uo pipefail

# Scheduled-task runs arrive wrapped in <scheduled-task>; nobody is there to
# answer, so stay silent. CLAUDE_CODE_SESSION_ATTENDED is 1 in those runs too.
prompt=$(jq -r '.prompt // ""')
[[ $prompt == "<scheduled-task"* ]] && exit 0

dir="$HOME/.claude/decisions"
[[ -d $dir ]] || exit 0

days_ago() { date -v-"$1"d +%F 2>/dev/null || date -d "$1 days ago" +%F; }
today=$(date +%F)
week_ago=$(days_ago 7)
two_weeks_ago=$(days_ago 14)

[[ "$(cat "$dir/.last-notified" 2>/dev/null)" == "$today" ]] && exit 0
last_review=$(cat "$dir/last-review" 2>/dev/null)
[[ -n $last_review && $last_review > $week_ago ]] && exit 0

# One tab-separated row per log file: date, mode, delegate_reason, check_by, outcome.
rows=$(find "$dir" -path "$dir/20*" -name '*.md' -print0 | xargs -0 awk '
  FNR == 1 { fm = 0; d = m = r = c = o = "" }
  /^---[[:space:]]*$/ {
    fm++
    if (fm == 2) printf "%s\t%s\t%s\t%s\t%s\n", substr(d, 1, 10), m, r, c, o
    next
  }
  fm == 1 && /^[a-z_]+:/ {
    key = $0; sub(/:.*/, "", key)
    val = $0; sub(/^[a-z_]+:[[:space:]]*/, "", val)
    sub(/[[:space:]]+#.*$/, "", val); sub(/[[:space:]]+$/, "", val)
    if (key == "date") d = val
    else if (key == "mode") m = val
    else if (key == "delegate_reason") r = val
    else if (key == "check_by") c = val
    else if (key == "outcome") o = val
  }')
[[ -n $rows ]] || exit 0

# Before the first review, wait until the oldest entry is a week old.
if [[ -z $last_review ]]; then
  oldest=$(cut -f1 <<<"$rows" | sort | head -1)
  [[ $oldest > $week_ago ]] && exit 0
fi

summary=$(awk -F'\t' -v today="$today" -v w1="$week_ago" -v w2="$two_weeks_ago" '
  $1 >= w1 { n++; if ($2 == "任せる") { del++; if ($3 == "分からない") dunno++ } }
  $1 >= w2 && $1 < w1 { pn++; if ($2 == "任せる") pdel++ }
  $4 != "" && $4 <= today && $5 == "" { overdue++ }
  END {
    rate = n ? sprintf("%d%%", del * 100 / n) : "-"
    prate = pn ? sprintf("%d%%", pdel * 100 / pn) : "-"
    printf "直近7日: 判断の場面 %d 回、うち任せる %d 回（%s）、そのうち「分からない」%d 回。その前の7日の任せる割合: %s。確認期限を過ぎて outcome が空の判断: %d 件。", n, del, rate, dunno, prate, overdue
  }' <<<"$rows")

msg="判断ログ（~/.claude/decisions）の振り返り時期です。前回の振り返り: ${last_review:-まだなし}。${summary}
この返答の冒頭でこの集計を伝え、「今やりますか、後にしますか」と聞く。伝えたら ~/.claude/decisions/.last-notified に今日の日付（${today}）を Write ツールで書く。
今やる場合: outcome が空で確認期限を過ぎた判断を1件ずつ見せ、当たりか外れかをユーザーに判定してもらい outcome に書く。Claude は判定しない。終えたら ~/.claude/decisions/last-review に今日の日付を書く。"

jq -n --arg ctx "$msg" '{hookSpecificOutput: {hookEventName: "UserPromptSubmit", additionalContext: $ctx}}'
