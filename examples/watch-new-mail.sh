#!/usr/bin/env bash
# 轮询新邮件：记住上次处理到的最大 UID，只处理更新的那几封。
#
#   MAILCLI_CONFIG=~/.mailcli-bot.json ./watch-new-mail.sh
#   watch -n 300 ./watch-new-mail.sh        # 每 5 分钟扫一次
#
# UID 在同一文件夹内单调递增；用 BODY.PEEK 读信，不会把邮件标成已读。
set -euo pipefail

MAILCLI="${MAILCLI:-mailcli}"
MAILBOX="${MAILBOX:-INBOX}"
WINDOW="${WINDOW:-50}"          # 每次看最近多少封
STATE="${STATE:-$HOME/.mailcli-last-uid}"
ATTACH_DIR="${ATTACH_DIR:-$HOME/mail/new}"

last=$(cat "$STATE" 2>/dev/null || echo 0)
now=$(date '+%F %T')
echo "[$now] last_uid=$last"

new_count=0
for uid in $("$MAILCLI" list --mailbox "$MAILBOX" --limit "$WINDOW" --uids); do
  # UID 是字符串，转成整数比较，避免前导 0 / 位数不一致
  if [ "$((10#$uid))" -le "$((10#$last))" ]; then
    continue
  fi
  echo "--- 新邮件 UID=$uid ---"
  "$MAILCLI" read --uid "$uid" --attach-dir "$ATTACH_DIR" || echo "读取 UID=$uid 失败" >&2
  last="$uid"
  new_count=$((new_count + 1))
done

echo "$last" > "$STATE"
echo "[$(date '+%F %T')] 处理 $new_count 封，水位更新为 $last"
