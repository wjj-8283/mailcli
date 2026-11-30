#!/usr/bin/env bash
# 把本地文件（日志、报表、备份）作为附件发出去，适合收尾通知。
#
#   TO=me@example.com SUBJECT="每日报表" ./send-report.sh ./report.pdf ./data.csv
#   TO=me@example.com BODY_TEXT="构建失败，见附件" ./send-report.sh ./build.log
set -euo pipefail

# 注意: MAC 的 bash 是 3.2，不能用 mapfile
if [ "$#" -eq 0 ]; then
  echo "用法: TO=you@example.com $0 <附件1> [附件2 ...]" >&2
  exit 2
fi

MAILCLI="${MAILCLI:-mailcli}"
TO="${TO:?请用 TO=... 指定收件人}"
SUBJECT="${SUBJECT:-邮件附件 $(date '+%F %H:%M')}"
BODY_TEXT="${BODY_TEXT:-见附件。}"

attach_args=()
for f in "$@"; do
  if [ ! -f "$f" ]; then
    echo "跳过不存在的附件: $f" >&2
    continue
  fi
  attach_args+=(--attach "$f")
done

if [ "${#attach_args[@]}" -eq 0 ]; then
  echo "没有可发送的附件" >&2
  exit 2
fi

"$MAILCLI" test --smtp >/dev/null
"$MAILCLI" send --to "$TO" --subject "$SUBJECT" --body "$BODY_TEXT" "${attach_args[@]}"
