# 邮箱服务商配置

mailcli 只做 IMAP/SMTP，不依赖任何服务商 SDK。下面是最常用的几家，照抄即可。

## 速查表

| 服务商 | preset | IMAP | SMTP | 认证方式 |
| --- | --- | --- | --- | --- |
| QQ 邮箱 | `qq` | `imap.qq.com:993` SSL | `smtp.qq.com:465` SSL | 授权码 |
| 163 邮箱 | `163` | `imap.163.com:993` SSL | `smtp.163.com:465` SSL | 授权码 |
| 126 邮箱 | `126` | `imap.126.com:993` SSL | `smtp.126.com:465` SSL | 授权码 |
| Gmail | `gmail` | `imap.gmail.com:993` SSL | `smtp.gmail.com:587` STARTTLS | 应用专用密码 |
| Outlook / Microsoft 365 | `outlook` | `outlook.office365.com:993` SSL | `smtp.office365.com:587` STARTTLS | 应用专用密码 / OAuth |
| iCloud | 手填 | `imap.mail.me.com:993` SSL | `smtp.mail.me.com:587` STARTTLS | App 专用密码 |
| 自建（Dovecot/Postfix 等） | 手填 | `<host>:993` | `<host>:465` 或 `587` | 账号密码 |
| 本地测试（GreenMail） | 手填 | `<host>:3143` 明文 | `<host>:3025` 明文 | 账号密码 |

```bash
mailcli config preset qq          # 写入主机和端口
mailcli config set user you@qq.com
mailcli config set password       # 交互式输入，不回显
mailcli test --all
```

不用 preset 就逐项填：

```bash
mailcli config set imap_host imap.example.com
mailcli config set imap_port 993
mailcli config set smtp_host smtp.example.com
mailcli config set smtp_port 587
mailcli config set ssl false      # 587 用 STARTTLS
```

## 拿到授权码 / 应用专用密码

**QQ 邮箱**：网页版 设置 → 账号 → 安全设置 → 生成授权码（开启 IMAP/SMTP 服务时会给）。授权码是 16 位，和登录密码完全不同。

**163 / 126**：网页版 设置 → POP3/SMTP/IMAP → 开启 IMAP/SMTP → 新增授权密码。网易系服务器要求客户端登录后先发 `ID` 命令，mailcli 在识别到 `163.com` / `126.com` 时会自动补上；如果你用别的工具连 163 报 `Unsafe Login`，原因就是缺这一步。

**Gmail**：Google 账号 → 安全性 → 两步验证（必须先开）→ 应用专用密码。注意：`smtp.gmail.com` 用 587 端口 + STARTTLS，对应 `ssl false`。

**Outlook / Microsoft 365**：账号安全 → 高级安全选项 → 应用密码。很多企业租户已强制 OAuth2，这类账号 `LOGIN` 认证会被拒，mailcli 目前不支持，见 README 的「已知限制」。

**iCloud**：Apple ID → 登录与安全 → App 专用密码。iCloud 的 `From` 必须与登录地址一致。

## 自建 / 本地服务器

自建邮件服务器或本地测试服务器经常不带 TLS，或者走的是内部 CA：

```bash
# 明文 IMAP 143 / 明文 SMTP 25（仅限本机或内网）
mailcli config set imap_host 127.0.0.1
mailcli config set imap_port 143
mailcli config set imap_ssl false
mailcli config set smtp_host 127.0.0.1
mailcli config set smtp_port 25
mailcli config set ssl false
mailcli config set smtp_starttls false
```

- `imap_ssl=false` 用 `imaplib.IMAP4`（明文），默认 `true` 走 `IMAP4_SSL`。
- `smtp_starttls` 只在 `ssl=false` 时起作用：默认先 STARTTLS，置 `false` 才是纯明文 SMTP。

GreenMail 这类测试服务器就是这种配置（IMAP 3143 / SMTP 3025，都是明文）：

```bash
java -Dgreenmail.setup.test.smtp -Dgreenmail.setup.test.imap \
     -Dgreenmail.users='me:pass@example.com' -Dgreenmail.users.login=email \
     -Dgreenmail.hostname=127.0.0.1 -jar greenmail-standalone-2.1.0.jar
```

## 常见报错对照

| 报错 | 多半是什么原因 |
| --- | --- |
| `IMAP 连接/登录失败 ... LOGIN failed` | 用了登录密码而不是授权码；或网页端没开 IMAP |
| `AUTHENTICATIONFAILED` / `Invalid credentials` | 授权码失效（重新生成）；Gmail 没开两步验证 |
| `Unsafe Login. Please contact kefu@188.com` | 163/126 缺 `ID` 命令；升级到本仓库最新版，或确认主机名匹配 `*.163.com` |
| `SMTP 连接/登录失败 ... 535` | SMTP 认证方式不对：465 要 `ssl true`，587 要 `ssl false` |
| `Connection refused` / 超时 | 端口被网络策略挡了（公司网、云主机安全组）；先 telnet 993/465 试端口 |
| `[SSL: CERTIFICATE_VERIFY_FAILED]` | 系统证书太旧或中间人代理；不要关校验，先修证书链 |
| `select 失败` / 文件夹打不开 | 文件夹名不对；中文文件夹 mailcli 会自动编码，但名字要和网页端一致 |

## 关于安全

- 授权码等同于邮箱的收发权限，只放 `~/.mailcli.json`（0600）或环境变量，不要进仓库、不要贴群里。
- 给自动化单独开一个授权码，泄漏了在网页端一键吊销，不影响其他设备。
- 邮件正文和附件是第三方内容，脚本里不要直接 `eval` / 拼进 shell；本项目所有输出都按纯文本打印。
