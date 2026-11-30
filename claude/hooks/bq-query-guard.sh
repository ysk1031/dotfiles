#!/bin/bash
# PreToolUse(Bash): decide whether a `bq query` needs a confirmation prompt.
# - `bq query --dry_run` alone: allow (free).
# - Other single-line `bq query`: run the same command with --dry_run first and
#   allow it when the estimated on-demand cost is at or below LIMIT_JPY.
# - Anything we cannot estimate safely: ask.
set -uo pipefail

LIMIT_JPY=100
JPY_PER_USD=150
USD_PER_TIB=6.25

input=$(cat)
cmd=$(jq -r '.tool_input.command // ""' <<<"$input")

bq_query='(^|[^[:alnum:]_.-])bq([[:space:]]+-[^[:space:]]+)*[[:space:]]+query([[:space:]]|$)'
unquoted=$(perl -0pe 's/(\\.)|\x27[^\x27]*\x27|"(?:[^"\\]|\\.)*"/defined $1 ? $1 : ""/gse' <<<"$cmd")
if ! grep -qE "$bq_query" <<<"$unquoted"; then
  exit 0
fi

decide() {
  jq -n --arg d "$1" --arg r "$2" '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: $d, permissionDecisionReason: $r}}'
  exit 0
}
ask() { decide ask "${1:-bq query は課金されます。実行してよいか確認してください。}"; }

# bq reads a quoted argument that starts with `--` as a flag and fails before it runs.
# Judged on top-level quoted arguments only, so a `"--x"` inside the SQL does not count.
if perl -0ne 'while (/(\\.)|(\x27[^\x27]*\x27|"(?:[^"\\]|\\.)*")/gs) { exit 0 if defined $2 && $2 =~ /^.--/s && substr($_, $-[2] - 1, 1) =~ /\s/ } exit 1' <<<"$cmd"; then
  decide deny "bq は先頭が -- の引数をフラグと読み、SQL として実行できません。SQL の先頭にコメント（-- ...）を書かず、コメントは WITH や SELECT の後ろに置いて、書き直して再実行してください。"
fi

cwd=$(jq -r '.cwd // ""' <<<"$input")

# Output redirects (`> out.csv`, `2>&1`) do not change the cost. Drop them outside
# quotes so the dry-run below never writes the file; the real command keeps them.
cmd=$(perl -0pe 's/('"'"'[^'"'"']*'"'"'|"[^"]*")|\s*(?:[12]?>>?\s*&[12]|[12]?>>?\s*[\w.\/~-]+)/defined $1 ? $1 : ""/ge' <<<"$cmd")

# Judge flags and operators on the text outside quotes, so SQL such as `a || b`
# or a literal '--dry_run' inside the query does not count.
# Whichever quote opens first wins: a ' inside "..." is literal there, and the
# $(...) it wraps still expands.
no_single=$(perl -0pe 's/(\\.)|'"'"'[^'"'"']*'"'"'|("(?:[^"\\]|\\.)*")/defined $1 ? $1 : defined $2 ? $2 : ""/gse' <<<"$cmd")
# Reading SQL from a plain file path (`$(cat x.sql)`, `< x.sql`) is safe to repeat
# in the dry-run. Any other $(...) or backtick still expands arbitrary commands.
path='[A-Za-z0-9_./~-]+'
no_single=$(sed -E "s/\\\$\\(cat[[:space:]]+${path}\\)//g" <<<"$no_single")
if grep -qE '\$\(|`' <<<"$no_single"; then ask; fi
bare=$(perl -0pe 's/"[^"]*"//g' <<<"$no_single")
bare=$(sed -E "s/(^|[[:space:]])<[[:space:]]*${path}//g" <<<"$bare")

# Not a simple single command: cannot run it safely for an estimate. A newline
# inside quotes (multi-line SQL) is fine; one outside quotes starts another command.
if [[ $bare == *$'\n'* ]] \
  || grep -qE '[;&|<>]' <<<"$bare" \
  || [[ $(grep -oE "$bq_query" <<<"$bare" | wc -l) -ne 1 ]]; then
  ask
fi

dry_flag='(^|[[:space:]])--dry_run(=true)?([[:space:]]|$)'
real_flag='(^|[[:space:]])(--nodry_run|--dry_run=(false|0))([[:space:]]|$)'
if grep -qE "$real_flag" <<<"$bare"; then
  ask
fi
if grep -qE "$dry_flag" <<<"$bare"; then
  decide allow "bq query --dry_run は課金されないため確認を省略しました。"
fi

# Inject --dry_run right after `query`, then require that the flag is visible
# outside quotes (a match inside the SQL text would not count).
dry_cmd=$(sed -E 's/(^|[^[:alnum:]_.-])(bq([[:space:]]+-[^[:space:]]+)*[[:space:]]+)query([[:space:]]|$)/\1\2query --dry_run\4/' <<<"$cmd")
dry_bare=$(perl -0pe "s/'[^']*'//g; s/\"[^\"]*\"//g" <<<"$dry_cmd")
if ! grep -qE "$dry_flag" <<<"$dry_bare"; then
  ask
fi

[[ -n $cwd && -d $cwd ]] && cd "$cwd"
out=$(perl -e 'alarm 20; exec @ARGV' bash -c "$dry_cmd" 2>&1 </dev/null)
rc=$?
# BigQuery rejects an invalid query at validation, before it runs or bills.
if [[ $rc -ne 0 ]] && grep -q 'Error in query string' <<<"$out"; then
  decide allow "bq query は SQL エラーで実行前に失敗するため課金されません。確認を省略しました。"
fi
# --format=json/prettyjson prints the job as JSON, --format=csv a bare number.
bytes=$(grep -oE 'process (upper bound of )?[0-9]+ bytes|"totalBytesProcessed": *"[0-9]+"|^[0-9]+$' <<<"$out" | head -1 | grep -oE '[0-9]+')
if [[ $rc -ne 0 || -z $bytes ]]; then
  ask "bq query の処理量を見積もれませんでした。dry-run の出力: $(tr '\n' ' ' <<<"$out" | cut -c1-200)"
fi

yen=$(awk -v b="$bytes" -v p="$USD_PER_TIB" -v r="$JPY_PER_USD" 'BEGIN { printf "%.0f", b / 1099511627776 * p * r }')
gb=$(awk -v b="$bytes" 'BEGIN { printf "%.1f", b / 1073741824 }')
msg="処理量 ${gb} GiB、概算 約${yen}円（オンデマンド ${USD_PER_TIB} USD/TiB、${JPY_PER_USD} 円/USD）。上限 ${LIMIT_JPY} 円。"
if awk -v y="$yen" -v l="$LIMIT_JPY" 'BEGIN { exit !(y > l) }'; then
  ask "bq query は上限を超える見込みです。${msg}"
fi
decide allow "bq query は上限以内のため確認を省略しました。${msg}"
