---
name: mailcli
description: 用全局安装的 mailcli 命令行工具读邮件、下载附件、发送带附件的邮件。当任务需要从邮箱读取正文/下载附件、或把处理结果作为附件发送到指定邮箱时使用；也用于检测 IMAP/SMTP 连接。mailcli 是纯 Python 标准库实现，安装在全局，任意目录可直接调用。
whenToUse: 当用户要求“从邮件读取内容/下载附件/把结果发到邮箱”，或要求连接 IMAP/SMTP、读收件箱、发送带附件邮件时使用。先 `mailcli test` 确认连接，再 `list` 找邮件、`read`/`download` 取内容，处理完 `send` 发送。
---

# mailcli — 邮箱 CLI（读取 / 附件 / 发送）

`mailcli` 是一个纯 Python 标准库实现的邮箱命令行工具，无第三方依赖。安装成全局命令后，
任意目录都能直接调用；不装也可以把 `mailcli.py` 拷走用 `python3 mailcli.py`。

```bash
pipx install git+https://github.com/wjj-8283/mailcli
mailcli --version        # 1.1.0
```

**连接信息存于 `~/.mailcli.json`（0600）或环境变量，不在代码里。**

## 常用命令

```
mailcli list   --limit 10                   # 列出收件箱最近 10 封（UID/发件人/主题/时间）
mailcli list   --limit 1 --uids             # 只输出 UID，给脚本用
mailcli read   --uid 123 --attach-dir ./in  # 读一封正文，并把附件下载到 ./in
mailcli download --uid 123 --outdir ./in    # 只下载一封邮件的附件
mailcli send   --to x@y.com --subject "S" --body "..." --attach ./a.pdf --attach ./b.txt
mailcli test   --all                        # 检测 IMAP + SMTP 连通性
mailcli config show/path                    # 查看配置
```

- 取信用 `--uid`（推荐，稳定）或 `--seq`（序号，删信后会漂移）。默认 mailbox 为 `INBOX`，
  可用 `--mailbox` 换文件夹（支持中文名）。
- 读信走 `BODY.PEEK`，不会把邮件标成已读。
- `read` 会打印正文（优先 text/plain，否则剥离 HTML 标签），有附件时会列出；加 `--attach-dir` 一并下载。
- `send` 支持 `--to`（可多个）、`--cc`、`--subject`、`--body` 或 `--body-file`、`--attach`（可多个）、`--reply-to`。
- 退出码：`0` 成功，`1` 连接/登录失败，`2` 参数或配置错误。

## 配置（一次性）

```
mailcli config preset qq      # 或 163 / 126 / gmail / outlook，自动填好主机/端口
mailcli config set  user you@example.com
mailcli config set  password ********      # 授权码/应用专用密码
mailcli config set  ssl true               # 465 SSL；如需 587 用 ssl false
mailcli config show
```

也可用环境变量覆盖（`MAILCLI_IMAP_HOST` / `MAILCLI_SMTP_HOST` / `MAILCLI_USER` /
`MAILCLI_PASSWORD` / `MAILCLI_SSL` 等），适用于不方便写入配置文件时。

## 典型工作流

1. `mailcli test --all` —— 确认 IMAP/SMTP 可用后再继续，失败则停下来检查凭据。
2. `mailcli list --limit 20 --mailbox INBOX` —— 找目标邮件，记录其 UID。
3. `mailcli read --uid <UID> --attach-dir ./received` —— 读取正文并下载附件到本地目录。
4. （处理附件 / 正文，产出结果文件）
5. `mailcli send --to <收件人> --subject <主题> --body-file ./结果.txt --attach ./结果.txt --attach ./附件`
   —— 把处理结果作为附件发送。
6. 校验发送结果并向用户反馈。

## 注意

- `password` 是**授权码 / 应用专用密码**，不是邮箱登录密码（QQ/163 需先在网页端开启 IMAP/SMTP 并生成授权码）。
- 配置文件 `~/.mailcli.json` 权限设为 0600，**不要提交进仓库、不要贴进对话或写进任何产物**。
- 发件默认用 `user`，如需不同发件人地址用 `config set from_addr ...`（部分服务商要求与登录一致）。
- SMTP 端口约定：`ssl true` → 465(SMTP_SSL)；`ssl false` → 587(STARTTLS)。
- 本地/内网明文服务器（GreenMail 等）：额外设 `imap_ssl false`（明文 IMAP）和 `smtp_starttls false`（明文 SMTP），见下节。
- `send` 会自动防护：若某个 `--attach` 文件与 `--body-file` 是同一个文件，会提示并跳过，避免把正文重复附加。
- 同名附件保存时不会互相覆盖，会变成 `name-1.pdf`、`name-2.pdf`。
- **用户只说「发到我的邮箱」但没给地址时，先问清楚，不要猜地址**；也不要把别人的邮箱当成默认值。

## 本地自测（GreenMail，不碰真实邮箱）

需要验证「发出去的正文/附件，读回来是否逐字节一致」时，用 GreenMail 起一个内存邮件服务器
（从 [GreenMail releases](https://github.com/greenmail-mail/greenmail/releases) 下载 standalone jar）：

```bash
java -Dgreenmail.setup.test.smtp -Dgreenmail.setup.test.imap \
     -Dgreenmail.users='me:pass@example.com' -Dgreenmail.users.login=email \
     -Dgreenmail.hostname=127.0.0.1 -jar /path/to/greenmail-standalone-2.1.0.jar
```

```json
{
  "imap_host": "127.0.0.1", "imap_port": 3143, "imap_ssl": false,
  "smtp_host": "127.0.0.1", "smtp_port": 3025, "ssl": false, "smtp_starttls": false,
  "user": "me@example.com", "password": "pass"
}
```

用 `--config /path/to/above.json` 跑 `send` / `read`，再用 sha256 比附件、逐字比正文即可。

## 安装这个 skill（DeepSeek Harness）

```bash
mkdir -p ~/.dsh/skills
cp -r skills/mailcli ~/.dsh/skills/        # 目录形式
# 或者把文件拷成单文件：cp skills/mailcli/SKILL.md ~/.dsh/skills/mailcli.md
```

其他 agent 工具（Claude Code、Codex 等）也能直接用：skill 正文就是一份普通的操作手册。
