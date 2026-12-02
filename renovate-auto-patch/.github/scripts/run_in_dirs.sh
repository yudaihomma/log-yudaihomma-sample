#!/usr/bin/env bash
# usage: run_in_dirs.sh '<ディレクトリ名の JSON 配列>' '<各ディレクトリで実行するコマンド>'
#
# Actions の課金は job ごとに 1 分へ切り上げられるため、ツールごとに matrix で job を分けず
# 1 job の中で順に回す。matrix の fail-fast: false と同じく、途中で落ちても残りを最後まで回す。
set -uo pipefail

dirs_json="$1"
command="$2"

failed=()
for dir in $(jq -r '.[]' <<<"$dirs_json"); do
  echo "::group::${dir}"
  if ! (cd "$dir" && bash -euo pipefail -c "$command") </dev/null; then
    failed+=("$dir")
  fi
  echo "::endgroup::"
done

if [ ${#failed[@]} -eq 0 ]; then
  exit 0
fi

for dir in "${failed[@]}"; do
  echo "::error::${dir} が失敗しました (上の ${dir} グループのログを参照)"
done
exit 1
