#!/bin/bash
# PreToolUse(Bash|Edit|Write|MultiEdit): a crit review reopened or stopped the wrong way shows no
# comments or opens a second window, so hold any crit command that opens, stops or rewrites a
# review until ~/.claude/references/crit-sessions.md has been read in this session.
set -uo pipefail

input=$(cat)
tool=$(jq -r '.tool_name // ""' <<<"$input")
guarded=""

case $tool in
  Edit | Write | MultiEdit)
    path=$(jq -r '.tool_input.file_path // ""' <<<"$input")
    [[ $path == */review.json ]] && guarded="${path} の編集"
    ;;
  Bash)
    cmd=$(jq -r '.tool_input.command // ""' <<<"$input")
    # A heredoc body is data (a commit message, a script), not commands to judge.
    cmd=$(awk '
      delim != "" { line = $0; sub(/^[\t ]+/, "", line); if (line == delim) delim = ""; next }
      match($0, /<<-?[ \t]*["'\'']?[A-Za-z_][A-Za-z0-9_]*/) {
        delim = substr($0, RSTART, RLENGTH); sub(/^<<-?[ \t]*["'\'']?/, "", delim)
      }
      { print }' <<<"$cmd")
    bare=$(sed -E "s/'[^']*'/Q/g; s/\"([^\"\\\\]|\\\\.)*\"/Q/g" <<<"$cmd")

    at_cmd='(^|[;&|({]|\$\(|(^|[[:space:]])(then|do|else)[[:space:]])[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+)*'
    while IFS= read -r seg; do
      seg=${seg:$(awk '{ print index($0, "crit") - 1 }' <<<"$seg")}
      seg=${seg%[;&|)<>]}
      read -ra words <<<"$seg"
      sub="" i=1 info=0
      while (( i < ${#words[@]} )); do
        case ${words[i]} in
          -o | --output | -p | --port | --host | --public-url | --share-url | --base-branch | --scope | --session | --forge) i=$((i + 2)) ;;
          -v | --version | -h | --help) info=1; i=$((i + 1)) ;;
          -*) i=$((i + 1)) ;;
          *) sub=${words[i]}; break ;;
        esac
      done
      (( info )) && [[ -z $sub ]] && continue
      case $sub in
        comment | comments | status | stats | config | check | auth | install | share | push | fetch | unpublish) ;;
        *) guarded="${seg}"; break ;;
      esac
    done < <(grep -oE "${at_cmd}crit([[:space:]][^;&|)<>]*)?([;&|)<>]|\$)" <<<"$bare")

    if [[ -z $guarded ]] && grep -qE 'review\.json' <<<"$cmd" \
      && grep -qE '(^|[[:space:];&|(])(cp|mv|tee|rsync)[[:space:]]|>>?[[:space:]]*[^[:space:]&]*review\.json|(^|[[:space:];&|(])sed[[:space:]]+(-[[:alpha:]]+[[:space:]]+)*-[[:alpha:]]*i' <<<"$cmd"; then
      guarded="review.json の書き換え"
    fi
    ;;
esac

[[ -z $guarded ]] && exit 0

transcript=$(jq -r '.transcript_path // ""' <<<"$input")
if [[ -f $transcript ]] \
  && jq -e -R -n 'any(inputs | fromjson? // empty | select(type == "object")
                      | .message.content? // empty | select(type == "array") | .[];
                    type == "object" and .type == "tool_use" and .name == "Read"
                    and ((.input.file_path? // "") | endswith("/references/crit-sessions.md")))' \
       "$transcript" >/dev/null; then
  exit 0
fi

reason="crit のレビューを開く・開き直す・止める・review.json を書き換える前に、~/.claude/references/crit-sessions.md を Read ツールで読んでください。開き直し方を間違えると、コメントが表示されなくなったり、別のウィンドウが増えたりします。止めた操作: ${guarded}"
jq -n --arg r "$reason" '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: $r}}'
