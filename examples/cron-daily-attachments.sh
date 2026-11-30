#!/usr/bin/env bash
# 每天把最新的 N 封邮件的附件下载到按日期分的目录，适合放 cron / launchd。
#
#   MAIL_DEST=~/mail LIMIT=5 ./cron-daily-attachments.sh
#
# cron 示例（绝对路径，注意 % 要转义成 \%）：
#   0 8 * * * /path/to/cron-daily-attachments.sh >> ~/mail/cron.log 2>&1
set -euo pipefail

MAILCLI="${MAILCLI:-mailcli}"
DEST="${MAIL_DEST:-$HOME/mail}"
LIMIT="${LIMIT:-1}"
MAILBOX="${MAILBOX:-INBOX}"

out="$DEST/$(date +%F)"
mkdir -p "$out"

# 先确认通道可用，别在定时任务里静默失败
"$MAILCLI" test --all >/dev/null

count=0
for uid in $("$MAILCLI" list --mailbox "$MAILBOX" --limit "$LIMIT" --uids); do
  echo "[$(date '+%F %T')] downloading UID=$uid -> $out"
  if "$MAILCLI" download --uid "$uid" --outdir "$out"; then
    count=$((count + 1))
  else
    echo "[$(date '+%F %T')] UID=$uid 没有附件或下载失败，跳过" >&2
  fi
done

echo "[$(date '+%F %T')] 处理 $count 封，目录 $out"
