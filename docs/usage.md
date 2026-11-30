# 使用场景

下面都是能直接跑的 shell，依赖只有 mailcli 本身 + 标准 Unix 工具。脚本版在 [../examples/](../examples/)。

## 1. 只下载「最新一封」的附件

```bash
uid=$(mailcli list --limit 1 --uids)
mailcli download --uid "$uid" --outdir "./inbox/$(date +%F)"
```

`--uids` 只输出 UID，每行一个，给 `$(...)` 用最稳，不用去 parse 表格。

## 2. 把某个文件夹里所有邮件的附件都导出来

`list` 支持 `--mailbox`，循环 UID 即可：

```bash
out="./attachments/$(date +%F)"
mkdir -p "$out"
for uid in $(mailcli list --mailbox "工作" --limit 100 --uids); do
  mailcli download --uid "$uid" --outdir "$out" || echo "skip $uid"
done
```

同名的附件不会互相覆盖（会变成 `合同-1.pdf`、`合同-2.pdf`）。

## 3. 本地处理完，把结果回信给原发件人

先读信拿到 `From`，再带着附件发回去：

```bash
uid=1287
from_addr=$(mailcli read --uid "$uid" | awk -F': *' '/^From/{print $2; exit}' | sed -n 's/.*<\(.*\)>/\1/p')
[ -n "$from_addr" ] || from_addr=$(mailcli read --uid "$uid" | awk -F': *' '/^From/{print $2; exit}')

# ...中间是你要做的处理，产出 ./result/ 下的文件...

mailcli send --to "$from_addr" --subject "Re: 处理结果" \
  --body "附件是处理后的结果。" \
  --attach ./result/report.pdf --attach ./result/data.csv
```

发件人是 `Name <a@b.com>` 形式时上面取尖括号里的地址；只有裸地址时走第二个分支。

## 4. 定时任务（cron / launchd）

macOS 的 cron 对路径敏感，写绝对路径最稳：

```cron
# 每天早上 8 点拉一次附件
0 8 * * * /Users/you/.local/bin/mailcli download --uid "$(/Users/you/.local/bin/mailcli list --limit 1 --uids)" --outdir "/Users/you/mail/$(date +\%F)" >> /Users/you/mail/cron.log 2>&1
```

launchd 用 `StartCalendarInterval`，`ProgramArguments` 里写 `mailcli` 的绝对路径（`command -v mailcli` 查）。

注意：cron 的环境变量和终端不同，**不要依赖 shell rc 里的配置**，凭据要么在 `~/.mailcli.json`，要么在 crontab 里显式 export。

## 5. 多个邮箱账号并存

配置文件可以随便指，用 `--config` 或 `MAILCLI_CONFIG` 切换：

```bash
mailcli --config ~/.mailcli-work.json list
MAILCLI_CONFIG=~/.mailcli-bot.json mailcli send --to me@example.com --subject ping --body ok
```

每个文件权限都是 0600，互不影响。

## 6. 服务器 / CI：不落盘凭据

```bash
export MAILCLI_IMAP_HOST=imap.qq.com
export MAILCLI_IMAP_PORT=993
export MAILCLI_SMTP_HOST=smtp.qq.com
export MAILCLI_SMTP_PORT=465
export MAILCLI_SSL=true
export MAILCLI_USER=bot@qq.com
export MAILCLI_PASSWORD="$MAIL_SECRET"     # 从 CI secret 注入

mailcli test --all                          # 先探活，失败别继续
mailcli send --to oncall@example.com --subject "build #$BUILD_ID failed" --body-file ./log.txt
```

环境变量优先级高于配置文件，所以同一台机器上「常驻账号 + 临时账号」可以共存。

## 7. 轮询新邮件（记录上次 UID）

UID 在同一文件夹内单调递增，记下最大值就能只处理新邮件：

```bash
state="$HOME/.mailcli-last-uid"
last=$(cat "$state" 2>/dev/null || echo 0)
for uid in $(mailcli list --limit 50 --uids); do
  [ "$uid" -gt "$last" ] || continue
  echo "新邮件 UID=$uid"
  mailcli read --uid "$uid" --attach-dir ./new
  last=$uid
done
echo "$last" > "$state"
```

完整版见 [examples/watch-new-mail.sh](../examples/watch-new-mail.sh)。`read` / `download` 用的是 `BODY.PEEK`，所以轮询不会把邮件标成已读，不影响你在网页端看到未读状态。

## 8. 在脚本里判断成功与否

| 退出码 | 含义 |
| --- | --- |
| `0` | 成功 |
| `1` | 连接 / 登录 / 发送失败（`test` 用它表示探活失败） |
| `2` | 参数或配置错误（缺 `--uid`、缺 host、配置文件坏） |
| `130` | Ctrl-C 中断 |

```bash
if mailcli test --all; then
  mailcli send --to a@b.com --subject hi --body ok
else
  echo "邮件通道不可用" >&2 && exit 1
fi
```

## 9. 本地用 GreenMail 自测（不碰真实邮箱）

GreenMail 是一个内存邮件服务器，收发都在进程里，起停干净，适合验证「发出去的正文和附件，读回来是不是一模一样」。

```bash
# 1. 起服务器（IMAP 3143 / SMTP 3025，均为明文）
java -Dgreenmail.setup.test.smtp -Dgreenmail.setup.test.imap \
     -Dgreenmail.users='me:pass@example.com' -Dgreenmail.users.login=email \
     -Dgreenmail.hostname=127.0.0.1 -jar greenmail-standalone-2.1.0.jar

# 2. 测试账号配置（注意 imap_ssl / smtp_starttls 都要 false）
cat > /tmp/greenmail.json <<'JSON'
{
  "imap_host": "127.0.0.1", "imap_port": 3143, "imap_ssl": false,
  "smtp_host": "127.0.0.1", "smtp_port": 3025, "ssl": false, "smtp_starttls": false,
  "user": "me@example.com", "password": "pass"
}
JSON

# 3. 发给自己：正文 + 附件
mailcli --config /tmp/greenmail.json send --to me@example.com \
  --subject "往返测试" --body-file ./body.txt --attach ./report.pdf

# 4. 读回来：正文打到屏幕，附件落到 ./back
uid=$(mailcli --config /tmp/greenmail.json list --uids)
mailcli --config /tmp/greenmail.json read --uid "$uid" --attach-dir ./back

# 5. 附件做字节级校验
shasum -a 256 ./report.pdf ./back/report.pdf
```

正文用眼睛或机器比对都行——`read` 输出的正文就在两条 72 个等号后的分隔线之间，
行尾空格会原样保留（`BODY.PEEK` + 不解码改写）。想自动化就比对 `read` 的 stdout 与 `body.txt`。

验证点至少要有：主题（中文/编码头）、正文逐字（含行尾空格）、附件 sha256、读后仍是 UNSEEN、两封信的 UID 不串。
