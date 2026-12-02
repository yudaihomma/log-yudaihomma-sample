#!/usr/bin/env bash
# usage: tests/test_run_in_dirs.sh
set -uo pipefail

script="$(cd "$(dirname "$0")/.." && pwd)/.github/scripts/run_in_dirs.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"
mkdir ok_a ok_b ng

failures=0
check() {
  if [ "$1" = "$2" ]; then
    echo "ok   - $3"
  else
    echo "FAIL - $3 (want $2, got $1)"
    failures=$((failures + 1))
  fi
}

"$script" '["ok_a","ok_b"]' 'touch ran' >/dev/null
check "$?" 0 "全部成功したら 0 で終わる"
check "$(ls ok_a/ran ok_b/ran 2>/dev/null | wc -l | tr -d ' ')" 2 "全部のディレクトリで実行する"

rm -f ok_a/ran ok_b/ran
out="$("$script" '["ok_a","ng","ok_b"]' 'if [ "$(basename "$PWD")" = ng ]; then exit 1; fi; touch ran')"
check "$?" 1 "1 つでも失敗したら 1 で終わる"
check "$(ls ok_a/ran ok_b/ran 2>/dev/null | wc -l | tr -d ' ')" 2 "途中で失敗しても残りを最後まで回す"
check "$(grep -c '::error::ng ' <<<"$out")" 1 "失敗したディレクトリの名前を出す"

"$script" '[]' 'exit 1' >/dev/null
check "$?" 0 "対象が無ければ何もせず 0 で終わる"

exit "$((failures > 0))"
