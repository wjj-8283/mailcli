# mailcli

> 一个文件的邮箱命令行工具：读信、下附件、发信。纯 Python 标准库，零依赖。  
> [English](README.en.md) · [邮箱服务商配置](docs/providers.md) · [使用场景](docs/usage.md)

```console
$ mailcli list --limit 5
mailbox=INBOX 共 1287 封，显示最近 5 封：
UID=    1287 | 2026-11-30 09:12 | GitHub <noreply@github.com>      | [wjj-8283/mailcli] 新的 star
UID=    1286 | 2026-11-30 08:44 | 期刊投稿系统 <submit@example.org>  | 稿件接收通知
UID=    1285 | 2026-11-29 22:03 | 12306 <12306@rails.com.cn>        | 购票成功通知
```

## 为什么又写一个

- **零依赖**：只用 `imaplib` / `smtplib` / `email`，装在最小化的机器上也不会缺包。整个工具是一个 `mailcli.py`，可以直接拷走跑。
- **能下附件、也能发附件**，一个命令搞定，方便塞进脚本和定时任务。
- **读信不改状态**：拉正文用 `BODY.PEEK`，不会把邮件标成已读（很多脚本工具会）。
- **凭据不写在代码里**：只读 `~/.mailcli.json`（0600）或环境变量，适合放服务器 / CI。
- **中文邮箱开箱可用**：内置 QQ / 163 / 126 / Gmail / Outlook 预设，网易系自动补 `ID` 命令（否则会碰到 `Unsafe Login`）。

## 安装

需要 Python 3.8+。推荐用 [pipx](https://pipx.pypa.io/) 或 [uv](https://docs.astral.sh/uv/) 装成全局命令：

```bash
pipx install git+https://github.com/wjj-8283/mailcli
# 或
uv tool install git+https://github.com/wjj-8283/mailcli
# 或
pip install --user git+https://github.com/wjj-8283/mailcli
```

不想装也行，单文件即全部功能：

```bash
curl -O https://raw.githubusercontent.com/wjj-8283/mailcli/main/mailcli.py
python3 mailcli.py --help
```

本地开发：`git clone https://github.com/wjj-8283/mailcli && cd mailcli && pipx install .`

## 快速开始

```bash
# 1. 配置（以 QQ 邮箱为例；163/126/Gmail/Outlook 换成对应 preset）
mailcli config preset qq
mailcli config set user you@qq.com
mailcli config set password          # 交互式输入，不回显

# 2. 先确认能不能连上，别等发信时才炸
mailcli test --all

# 3. 用起来
mailcli list --limit 10
mailcli read --uid 1287
mailcli read --uid 1287 --attach-dir ./attachments
mailcli send --to someone@example.com --subject "报告" \
    --body-file ./report.txt --attach ./report.pdf
```

> `password` 填的是**授权码 / 应用专用密码**，不是邮箱登录密码。QQ、163、Gmail 都需要先在网页端开启 IMAP/SMTP 并生成授权码，见 [服务商配置](docs/providers.md)。

## 命令

| 命令 | 作用 |
| --- | --- |
| `mailcli list [--mailbox INBOX] [--limit 10] [--uids]` | 列出最近邮件：UID、时间、发件人、主题；`--uids` 只吐 UID |
| `mailcli read --uid <UID> [--attach-dir DIR]` | 读正文；给了 `--attach-dir` 就顺手下载附件 |
| `mailcli download --uid <UID> --outdir DIR` | 只下载附件 |
| `mailcli send --to A [--cc B] --subject S --body T --attach F` | 发信，可多个收件人 / 抄送 / 附件 |
| `mailcli test [--all\|--imap\|--smtp]` | 测 IMAP/SMTP 连通性，不发送任何邮件 |
| `mailcli config show\|path\|preset\|set\|unset` | 配置管理 |

细节：

- 取信优先用 `--uid`（稳定）；`--seq` 是 IMAP 序号，删信后会漂移。两者只能二选一。
- `--mailbox` 支持中文文件夹名（内部自动做 modified UTF-7 编码）。
- `--attach` 可重复；若同一文件既是 `--body-file` 又是 `--attach`，会自动跳过重复附加。
- 附件重名不会互相覆盖，会存成 `name-1.pdf`；文件名里的路径分隔符、`:`、`?` 等会被替换掉。
- `read` / `download` 用 `BODY.PEEK`，不改变已读/未读状态。
- 退出码：`0` 成功，`1` 连接或登录失败，`2` 参数/配置错误。

## 配置

配置文件默认 `~/.mailcli.json`，写入时权限 `0600`。优先级：**环境变量 > 配置文件 > 内置默认值**。

| 键 | 环境变量 | 说明 | 默认 |
| --- | --- | --- | --- |
| `imap_host` | `MAILCLI_IMAP_HOST` | IMAP 主机 | — |
| `imap_port` | `MAILCLI_IMAP_PORT` | IMAP 端口（恒 SSL） | `993` |
| `smtp_host` | `MAILCLI_SMTP_HOST` | SMTP 主机 | — |
| `smtp_port` | `MAILCLI_SMTP_PORT` | SMTP 端口 | `465` |
| `ssl` | `MAILCLI_SSL` | `true` 走 SSL(465)，`false` 走 STARTTLS(587) | `true` |
| `imap_ssl` | `MAILCLI_IMAP_SSL` | `false` 用明文 IMAP（本地/内网测试，如 GreenMail） | `true` |
| `smtp_starttls` | `MAILCLI_SMTP_STARTTLS` | 仅 `ssl=false` 时生效；`false` 用明文 SMTP（本地中继） | `true` |
| `user` | `MAILCLI_USER` | 登录邮箱完整地址 | — |
| `password` | `MAILCLI_PASSWORD` | 授权码 / 应用专用密码 | — |
| `from_addr` | `MAILCLI_FROM` | 发件人地址 | 同 `user` |

另有 `MAILCLI_CONFIG` 指定配置文件路径，等价于命令行 `--config <path>`，可用来管多个邮箱账号。

> 安全提醒：配置文件里是明文的授权码（工具本身不加密）。请确保 `~/.mailcli.json` 是 `0600`、不要提交进任何仓库；服务器/CI 上更推荐用环境变量注入，或给邮箱单独申请一个只用于自动化的授权码，随时可在网页端吊销。

## 常见场景

```bash
# 每天把最新一封的附件拉到按日期分的目录（cron 示例）
0 8 * * * mailcli download --uid "$(mailcli list --limit 1 --uids)" --outdir "$HOME/mail/$(date +\%F)"

# 服务器上用环境变量，不落盘
export MAILCLI_IMAP_HOST=imap.qq.com MAILCLI_SMTP_HOST=smtp.qq.com
export MAILCLI_USER=bot@qq.com MAILCLI_PASSWORD="$MAIL_PASSWORD"
mailcli test --all && mailcli send --to me@example.com --subject hi --body ok
```

更多（多账号、定时汇总、把处理结果回信给发件人、用 GreenMail 本地自测）见 [docs/usage.md](docs/usage.md)，可直接运行的脚本在 [examples/](examples/)。

### 本地自测（GreenMail）

不需要真实邮箱，起一个内存邮件服务器就能验证收发、附件和 uid 语义：

```bash
java -Dgreenmail.setup.test.smtp -Dgreenmail.setup.test.imap \
     -Dgreenmail.users='me:pass@example.com' -Dgreenmail.users.login=email \
     -Dgreenmail.hostname=127.0.0.1 -jar greenmail-standalone-2.1.0.jar
```

配置里把 `imap_ssl` / `smtp_starttls` 都设为 `false`（GreenMail 的 3143/3025 是明文端口），即可
`mailcli send` 发给自己再 `mailcli read` 读回，逐字节比对正文与附件。完整用例见
[docs/usage.md 第 9 节](docs/usage.md)。

## Agent skill（可选）

仓库里带了一份给 AI agent 用的 skill：[`skills/mailcli/SKILL.md`](skills/mailcli/SKILL.md)。它是 DeepSeek Harness 的 skill 格式，其他 agent 工具也能当操作手册读。里面固化了「先 `test` 探活 → `list` 找信 → `read`/`send`」的流程，以及授权码不许落盘、不许猜收件人地址这类约束。

```bash
mkdir -p ~/.dsh/skills && cp -r skills/mailcli ~/.dsh/skills/
```

## 已知限制

- 只支持 `LOGIN` 认证，**不支持 OAuth2**（Gmail/Outlook 需要开应用专用密码；启用强制 OAuth 的租户用不了）。
- 没有搜索、移动、删除、标记已读等邮箱管理命令；追求这个方向请用 `mutt` / `aerc` / `himalaya`。
- 只发纯文本正文，不写 HTML 邮件。
- 下载的是整封邮件再解析附件，超大邮件（几百 MB）会比较慢。

## 贡献

单文件项目，改动请保持「纯标准库 + 不加依赖」。提 PR 前至少跑通：

```bash
python3 -m py_compile mailcli.py
./mailcli.py --help && ./mailcli.py --version
```

## License

[MIT](LICENSE)

---

如果这个工具帮你省了事，点个 Star 就行。
