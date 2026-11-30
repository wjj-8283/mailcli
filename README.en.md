# mailcli

> A single-file mail CLI: list, read, download attachments, send. Standard library only, zero dependencies.  
> [中文](README.md) · [Provider setup](docs/providers.md) · [Recipes](docs/usage.md)

```console
$ mailcli list --limit 5
mailbox=INBOX 共 1287 封，显示最近 5 封：
UID=    1287 | 2026-11-30 09:12 | GitHub <noreply@github.com>      | [wjj-8283/mailcli] new star
UID=    1286 | 2026-11-30 08:44 | Journal <submit@example.org>     | Manuscript accepted
UID=    1285 | 2026-11-29 22:03 | 12306 <12306@rails.com.cn>        | Ticket confirmed
```

## Why another one

- **No dependencies.** Only `imaplib` / `smtplib` / `email`. The whole tool is one `mailcli.py` you can copy to any box.
- **Attachments both ways** — download and send in one command, so it drops straight into shell scripts and cron.
- **Reading does not mark mail as read.** It fetches with `BODY.PEEK`, which most script wrappers get wrong.
- **No credentials in code.** Config lives in `~/.mailcli.json` (mode 0600) or environment variables — server/CI friendly.
- **Chinese providers work out of the box.** Built-in presets for QQ / 163 / 126 / Gmail / Outlook; NetEase accounts get the required `ID` command automatically (otherwise you hit `Unsafe Login`).

## Install

Python 3.8+. Use [pipx](https://pipx.pypa.io/) or [uv](https://docs.astral.sh/uv/):

```bash
pipx install git+https://github.com/wjj-8283/mailcli
# or
uv tool install git+https://github.com/wjj-8283/mailcli
# or
pip install --user git+https://github.com/wjj-8283/mailcli
```

Or just grab the single file:

```bash
curl -O https://raw.githubusercontent.com/wjj-8283/mailcli/main/mailcli.py
python3 mailcli.py --help
```

For hacking on it: `git clone https://github.com/wjj-8283/mailcli && cd mailcli && pipx install .`

## Quick start

```bash
# 1. Configure (QQ mail shown; swap the preset for 163 / 126 / gmail / outlook)
mailcli config preset qq
mailcli config set user you@qq.com
mailcli config set password          # prompted, not echoed

# 2. Verify connectivity before you actually need it
mailcli test --all

# 3. Use it
mailcli list --limit 10
mailcli read --uid 1287
mailcli read --uid 1287 --attach-dir ./attachments
mailcli send --to someone@example.com --subject "Report" \
    --body-file ./report.txt --attach ./report.pdf
```

> `password` is an **app password / authorization code**, not your login password. QQ, 163 and Gmail all require enabling IMAP/SMTP in their web UI and generating one — see [provider setup](docs/providers.md).

## Commands

| Command | What it does |
| --- | --- |
| `mailcli list [--mailbox INBOX] [--limit 10] [--uids]` | Recent mail: UID, date, sender, subject; `--uids` prints bare UIDs |
| `mailcli read --uid <UID> [--attach-dir DIR]` | Print the body; downloads attachments when `--attach-dir` is given |
| `mailcli download --uid <UID> --outdir DIR` | Attachments only |
| `mailcli send --to A [--cc B] --subject S --body T --attach F` | Send, with multiple recipients / CC / attachments |
| `mailcli test [--all\|--imap\|--smtp]` | Check IMAP/SMTP connectivity; sends nothing |
| `mailcli config show\|path\|preset\|set\|unset` | Configuration |

Notes:

- Prefer `--uid` (stable). `--seq` is the IMAP sequence number and shifts when mail is deleted. The two are mutually exclusive.
- `--mailbox` accepts non-ASCII folder names (modified UTF-7 is handled for you).
- `--attach` is repeatable. A file used as both `--body-file` and `--attach` is attached only once.
- Colliding attachment names are saved as `name-1.pdf`; path separators and `:` `?` etc. in filenames are sanitized.
- `read` / `download` use `BODY.PEEK`, so messages stay unread.
- Exit codes: `0` ok, `1` connect/login failure, `2` bad arguments or config.

## Configuration

Default file: `~/.mailcli.json`, written with mode `0600`. Precedence: **env vars > config file > defaults**.

| Key | Env var | Meaning | Default |
| --- | --- | --- | --- |
| `imap_host` | `MAILCLI_IMAP_HOST` | IMAP host | — |
| `imap_port` | `MAILCLI_IMAP_PORT` | IMAP port (always SSL) | `993` |
| `smtp_host` | `MAILCLI_SMTP_HOST` | SMTP host | — |
| `smtp_port` | `MAILCLI_SMTP_PORT` | SMTP port | `465` |
| `ssl` | `MAILCLI_SSL` | `true` = SSL (465), `false` = STARTTLS (587) | `true` |
| `imap_ssl` | `MAILCLI_IMAP_SSL` | `false` = plain IMAP (local/self-hosted, e.g. GreenMail) | `true` |
| `smtp_starttls` | `MAILCLI_SMTP_STARTTLS` | only when `ssl=false`; `false` = plain SMTP | `true` |
| `user` | `MAILCLI_USER` | Full login address | — |
| `password` | `MAILCLI_PASSWORD` | App password / auth code | — |
| `from_addr` | `MAILCLI_FROM` | From header | same as `user` |

`MAILCLI_CONFIG` (or `--config <path>`) points at an alternative config file — handy for several accounts.

> Security: the auth code is stored in plain text (the tool does not encrypt it). Keep `~/.mailcli.json` at `0600`, never commit it, and on servers prefer env vars or a dedicated revocable app password.

## Recipes

```bash
# Cron: pull attachments of the newest mail into a dated folder
0 8 * * * mailcli download --uid "$(mailcli list --limit 1 --uids)" --outdir "$HOME/mail/$(date +\%F)"

# Server / CI: nothing on disk
export MAILCLI_IMAP_HOST=imap.qq.com MAILCLI_SMTP_HOST=smtp.qq.com
export MAILCLI_USER=bot@qq.com MAILCLI_PASSWORD="$MAIL_PASSWORD"
mailcli test --all && mailcli send --to me@example.com --subject hi --body ok
```

More in [docs/usage.md](docs/usage.md); runnable scripts live in [examples/](examples/).

### Self-test with GreenMail

No real mailbox needed — a throwaway in-memory server is enough to verify send/receive,
attachment bytes and UID semantics:

```bash
java -Dgreenmail.setup.test.smtp -Dgreenmail.setup.test.imap \
     -Dgreenmail.users='me:pass@example.com' -Dgreenmail.users.login=email \
     -Dgreenmail.hostname=127.0.0.1 -jar greenmail-standalone-2.1.0.jar
```

Point `imap_ssl` and `smtp_starttls` at `false` (GreenMail's 3143/3025 are plain-text ports), then
`mailcli send` to yourself and `mailcli read` it back, comparing body and attachment bytes.

## Agent skill (optional)

The repo ships an agent skill at [`skills/mailcli/SKILL.md`](skills/mailcli/SKILL.md) — DeepSeek Harness skill
format, readable as a plain playbook by any other agent tool. It encodes the test → list → read/send workflow
plus the safety rules (never persist app passwords, never guess a recipient address).

```bash
mkdir -p ~/.dsh/skills && cp -r skills/mailcli ~/.dsh/skills/
```

## Limitations

- `LOGIN` auth only — **no OAuth2**. Gmail/Outlook need an app password, and tenants that enforce OAuth-only will not work.
- No search, move, delete or mark-read verbs. If that is what you want, use `mutt` / `aerc` / `himalaya`.
- Plain-text bodies only; it does not compose HTML mail.
- It fetches the whole message before extracting attachments, so very large (hundreds of MB) messages are slow.

## Contributing

Single-file project: keep it standard-library-only, no new dependencies. Before a PR:

```bash
python3 -m py_compile mailcli.py
./mailcli.py --help && ./mailcli.py --version
```

## License

[MIT](LICENSE)
