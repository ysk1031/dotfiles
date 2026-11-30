#!/bin/bash
# PreToolUse(Bash): decide whether a `curl` needs a confirmation prompt.
# Allow only a read-only GET to a host in curl-allow-hosts.txt, optionally piped into a
# text filter. Everything else (unknown host, data upload, file write, shell
# expansion, chaining, redirects) asks.
set -uo pipefail

# Allowed hosts live in curl-allow-hosts.txt next to this script. A missing file
# means an empty list, so every curl asks.
ALLOW_FILE="$(cd "$(dirname "$0")" && pwd)/curl-allow-hosts.txt"
allowed_hosts() { sed -E 's/#.*//; s/^[[:space:]]+|[[:space:]]+$//g; /^$/d' "$ALLOW_FILE" 2>/dev/null; }
SAFE_FILTERS='jq|head|tail|grep|wc|sort|uniq|cut|tr'

input=$(cat)
cmd=$(jq -r '.tool_input.command // ""' <<<"$input")

unquoted=$(sed -E "s/'[^']*'//g; s/\"[^\"]*\"//g" <<<"$cmd")
if ! grep -qE '(^|[^[:alnum:]_.-])curl([[:space:]]|$)' <<<"$unquoted"; then
  exit 0
fi

decide() {
  jq -n --arg d "$1" --arg r "$2" '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: $d, permissionDecisionReason: $r}}'
  exit 0
}
ask() { decide ask "${1:-curl の宛先または使い方を確認してください。}"; }

# 2>&1 / 2>/dev/null do not change what curl does.
simple=$(perl -pe 's/\s*[12]?>>?\s*(&[12]|\/dev\/null)//g' <<<"$cmd")
simple_unq=$(sed -E "s/'[^']*'//g; s/\"[^\"]*\"//g" <<<"$simple")

if [[ $(wc -l <<<"$simple") -gt 1 ]] || grep -qE '[;&<>]' <<<"$simple_unq" || grep -qE '\$\(|`' <<<"$simple"; then
  ask "curl に連結・展開・リダイレクトが含まれるため確認します。"
fi
# `||` and `|&` are not plain pipes.
if grep -qE '\|\||\|&' <<<"$simple_unq"; then
  ask "curl に連結が含まれるため確認します。"
fi

# Split on pipes outside quotes: first segment must be the curl, the rest safe filters.
first=${simple_unq%%|*}
if [[ $simple_unq == *'|'* ]]; then
  rest=${simple_unq#*|}
  while IFS= read -r seg; do
    w=$(awk '{print $1}' <<<"$seg")
    if ! grep -qxE "$SAFE_FILTERS" <<<"$w"; then
      ask "curl の出力を ${w:-不明なコマンド} に渡すため確認します。"
    fi
  done < <(tr '|' '\n' <<<"$rest")
fi
if ! grep -qE '^[[:space:]]*curl([[:space:]]|$)' <<<"$first"; then
  ask "curl が先頭のコマンドではないため確認します。"
fi

# Flags that send data, write files, or change the method. Inspect the raw text so
# a flag inside quotes (a value) is not mistaken, then check the full text too.
flags='(^|[[:space:]])(-d|-F|-T|-o|-O|-X|-K|-u|-b|-c|--data[a-z-]*|--form[a-z-]*|--upload-file|--output|--remote-name[a-z-]*|--request|--config|--user|--cookie[a-z-]*|--json|--netrc[a-z-]*|--proxy[a-z-]*|-x|--unix-socket|--connect-to|--resolve)([[:space:]=]|$)'
if grep -qE "$flags" <<<"$first"; then
  ask "curl にデータ送信・ファイル書き込み・メソッド変更のオプションが含まれるため確認します。"
fi
# Combined short flags such as -sSo / -fsSLd.
if grep -qE '(^|[[:space:]])-[A-Za-z]*[dFToOXKubcx][A-Za-z]*([[:space:]]|$)' <<<"$first"; then
  ask "curl にデータ送信・ファイル書き込みを含みうる短縮オプションがあるため確認します。"
fi

# Every URL must be on an allowed host. Use the original text so quoted URLs count.
urls=$(grep -oE "https?://[^[:space:]'\"|]+" <<<"$cmd" | sed -E 's#^https?://##; s#^[^/@]*@##')
if [[ -z $urls ]]; then
  ask "curl の宛先 URL を判定できないため確認します。"
fi
while IFS= read -r u; do
  host=$(sed -E 's#[/?#].*$##; s#:[0-9]+$##' <<<"$u")
  if ! allowed_hosts | grep -qxF -- "$host"; then
    ask "curl の宛先 ${host} は許可リストにないため確認します。"
  fi
done <<<"$urls"
# A bare host without a scheme (curl example.com) is not covered by the URL scan.
if grep -qE '(^|[[:space:]])[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/|[[:space:]]|$)' <<<"$(sed -E 's#https?://[^[:space:]]*##g; s/(^|[[:space:]])-[^[:space:]]+//g' <<<"$first")"; then
  ask "curl にスキームなしの宛先があるため確認します。"
fi

decide allow "curl は許可リスト内の宛先への読み取りのため確認を省略しました。"
