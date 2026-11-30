#!/usr/bin/env python3
"""
mailcli — 极简邮箱命令行工具（纯 Python 标准库，零第三方依赖）。

    列出邮件、读正文、下载附件、发带附件的邮件、测试 IMAP/SMTP 连通性。

子命令：
  list      列出某文件夹内最近的邮件（UID / 时间 / 发件人 / 主题）
  read      读一封邮件正文，可顺带把附件下载到目录
  download  只下载一封邮件的附件
  send      发一封邮件，可带多个附件
  test      检测 IMAP / SMTP 连接（不发送、不拉全量）
  config    查看 / 写入连接配置（默认 ~/.mailcli.json，权限 0600）

设计原则：
  1. 纯标准库，一个文件，`pipx install .` 或直接 `python3 mailcli.py` 都能跑；
  2. 凭据只放配置文件或环境变量，代码里不存任何账号；
  3. 读信用 BODY.PEEK，不会把邮件标成已读。

配置项（环境变量优先于配置文件）：
  imap_host   IMAP 主机，如 imap.qq.com
  imap_port   IMAP 端口，SSL 默认 993
  smtp_host   SMTP 主机，如 smtp.qq.com
  smtp_port   SMTP 端口，SSL 默认 465；STARTTLS 用 587
  ssl         true = SMTP 走 SSL(465)；false = 走 STARTTLS(587)。
  imap_ssl    true = IMAP 走 SSL(993)；false = 明文 IMAP（本地/内网测试，如 GreenMail）。
  user        登录邮箱（完整地址）
  password    授权码 / 应用专用密码（不是邮箱登录密码）
  from_addr   发件人地址，默认等于 user

对应环境变量：
  MAILCLI_IMAP_HOST  MAILCLI_IMAP_PORT  MAILCLI_SMTP_HOST  MAILCLI_SMTP_PORT
  MAILCLI_SSL  MAILCLI_IMAP_SSL  MAILCLI_SMTP_STARTTLS
  MAILCLI_USER  MAILCLI_PASSWORD  MAILCLI_FROM
  MAILCLI_CONFIG（自定义配置文件路径）

示例：
  mailcli config preset qq                  # 填好主机 / 端口
  mailcli config set user you@qq.com
  mailcli config set password               # 交互式输入，不回显
  mailcli test --all

  mailcli list --limit 10
  mailcli read --uid 123 --attach-dir ./attachments
  mailcli send --to a@b.com --subject "结果" --body-file r.txt --attach r.txt
"""
from __future__ import annotations

import argparse
import base64
import getpass
import html as html_mod
import imaplib
import json
import mimetypes
import os
import re
import smtplib
import sys
from email import message_from_bytes
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formatdate, getaddresses, parsedate_to_datetime

__version__ = "1.1.0"

DEFAULT_CONFIG_NAME = ".mailcli.json"

# 常用邮箱预设：IMAP 恒 993 SSL；SMTP 465 SSL 或 587 STARTTLS
PRESETS = {
    "qq": {
        "imap_host": "imap.qq.com",
        "imap_port": 993,
        "smtp_host": "smtp.qq.com",
        "smtp_port": 465,
        "ssl": True,
        "imap_ssl": True,
        "smtp_starttls": True,
    },
    "163": {
        "imap_host": "imap.163.com",
        "imap_port": 993,
        "smtp_host": "smtp.163.com",
        "smtp_port": 465,
        "ssl": True,
        "imap_ssl": True,
        "smtp_starttls": True,
    },
    "126": {
        "imap_host": "imap.126.com",
        "imap_port": 993,
        "smtp_host": "smtp.126.com",
        "smtp_port": 465,
        "ssl": True,
        "imap_ssl": True,
        "smtp_starttls": True,
    },
    "gmail": {
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "ssl": False,
        "imap_ssl": True,
        "smtp_starttls": True,
    },
    "outlook": {
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "ssl": False,
        "imap_ssl": True,
        "smtp_starttls": True,
    },
}

# 允许通过环境变量覆盖的键
ENV_MAP = {
    "imap_host": "MAILCLI_IMAP_HOST",
    "imap_port": "MAILCLI_IMAP_PORT",
    "smtp_host": "MAILCLI_SMTP_HOST",
    "smtp_port": "MAILCLI_SMTP_PORT",
    "ssl": "MAILCLI_SSL",
    "imap_ssl": "MAILCLI_IMAP_SSL",
    "smtp_starttls": "MAILCLI_SMTP_STARTTLS",
    "user": "MAILCLI_USER",
    "password": "MAILCLI_PASSWORD",
    "from_addr": "MAILCLI_FROM",
}

CONFIG_KEYS = list(ENV_MAP)

DEFAULTS = {
    "imap_port": 993,
    "smtp_port": 465,
    "ssl": True,
    "imap_ssl": True,
    "smtp_starttls": True,
    "from_addr": "",
}


class CliError(Exception):
    """预期内的用户错误：只打印一行提示，不吐 traceback。"""


# ---------------------------------------------------------------- config
def config_path(explicit: str = None) -> str:
    """配置文件路径：--config > MAILCLI_CONFIG > ~/.mailcli.json。"""
    if explicit:
        return os.path.abspath(os.path.expanduser(explicit))
    env = os.environ.get("MAILCLI_CONFIG")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return os.path.expanduser("~/" + DEFAULT_CONFIG_NAME)


def _coerce(key: str, value):
    if key in ("imap_port", "smtp_port"):
        try:
            return int(value)
        except (TypeError, ValueError):
            raise CliError(f"{key} 需要整数端口，收到 {value!r}")
    if key in ("ssl", "imap_ssl", "smtp_starttls"):
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("1", "true", "yes", "on")
    return str(value)


def _load_config(path: str) -> dict:
    cfg = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            raise CliError(f"无法读取配置文件 {path}: {e}")
    for key, env in ENV_MAP.items():
        val = os.environ.get(env)
        if val is not None and val != "":
            cfg[key] = _coerce(key, val)
    return cfg


def _save(cfg: dict, path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    # 先写临时文件再改名，避免写一半留下坏配置
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2, sort_keys=True)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _effective_cfg(cfg: dict) -> dict:
    eff = dict(DEFAULTS)
    eff.update(cfg)
    if not eff.get("from_addr"):
        eff["from_addr"] = eff.get("user", "")
    return eff


def _mask(value: str) -> str:
    if not value:
        return ""
    return value[:3] + "****"


def _cmd_config(args, path: str) -> int:
    if args.subcmd in (None, "show"):
        cfg = _load_config(path)
        if not cfg:
            print("(尚无配置，用 `mailcli config preset <qq|163|126|gmail|outlook>` "
                  "或 `mailcli config set <key> <value>` 写入)")
            return 0
        print(f"# {path}")
        for k in sorted(cfg):
            v = _mask(str(cfg[k])) if k == "password" else cfg[k]
            print(f"{k:12} = {v}")
        return 0
    if args.subcmd == "path":
        print(path)
        return 0
    if args.subcmd == "preset":
        name = args.provider
        if name not in PRESETS:
            raise CliError(f"未知预设 {name!r}，可选：{', '.join(PRESETS)}")
        cfg = _load_config(path)
        cfg.update(PRESETS[name])
        _save(cfg, path)
        print(f"已应用预设 {name}")
        return 0
    if args.subcmd == "set":
        cfg = _load_config(path)
        value = args.value
        if args.key == "password" and value is None:
            value = getpass.getpass("授权码 / 应用专用密码（不回显）: ")
            if not value:
                raise CliError("密码为空，未写入")
        elif value is None:
            raise CliError(f"缺少 {args.key} 的值")
        cfg[args.key] = _coerce(args.key, value)
        _save(cfg, path)
        print(f"已设置 {args.key}")
        return 0
    if args.subcmd == "unset":
        cfg = _load_config(path)
        if args.key in cfg:
            cfg.pop(args.key)
            _save(cfg, path)
            print(f"已移除 {args.key}")
        else:
            print(f"配置里没有 {args.key}")
        return 0
    raise CliError(f"未知 config 子命令 {args.subcmd!r}")


# ---------------------------------------------------------------- imap
def _connect_imap(eff: dict):
    host = eff.get("imap_host")
    user = eff.get("user")
    pw = eff.get("password")
    if not host or not user or not pw:
        raise CliError("缺少 imap_host / user / password，先跑 `mailcli config preset` + `config set`")
    port = int(eff.get("imap_port", 993))
    try:
        if eff.get("imap_ssl", True):
            imap = imaplib.IMAP4_SSL(host, port)
        else:
            imap = imaplib.IMAP4(host, port)
        imap.login(user, pw)
    except imaplib.IMAP4.error as e:
        raise CliError(f"IMAP 连接/登录失败（{host}:{port}）：{e}")
    except OSError as e:
        raise CliError(f"IMAP 网络错误（{host}:{port}）：{e}")
    _imap_identify(imap, host)
    return imap


def _imap_identify(imap, host: str) -> None:
    """网易系（163/126）登录后必须发 ID 命令，否则后续 SELECT 报 Unsafe Login。"""
    if not host or not re.search(r"(^|\.)(163|126)\.com$", host):
        return
    try:
        imap._simple_command(  # noqa: SLF001 —— imaplib 没提供公开的 ID
            "ID", '("name" "mailcli" "version" "%s" "vendor" "mailcli")' % __version__)
        imap._untagged_response("OK", [None], "ID")  # noqa: SLF001
    except Exception:
        pass  # 有些服务器不认 ID，失败就算了，别挡住正常流程


def _imap_utf7(name: str) -> str:
    """IMAP 文件夹名用 modified UTF-7；纯 ASCII 名称原样返回。"""
    try:
        name.encode("ascii")
        return name
    except UnicodeEncodeError:
        pass
    out = []
    buf = []

    def flush():
        if not buf:
            return
        b64 = base64.b64encode("".join(buf).encode("utf-16-be"))
        out.append("&" + b64.decode("ascii").rstrip("=").replace("/", ",") + "-")
        buf.clear()

    for ch in name:
        if 0x20 <= ord(ch) <= 0x7E and ch != "&":
            flush()
            out.append(ch)
        elif ch == "&":
            flush()
            out.append("&-")
        else:
            buf.append(ch)
    flush()
    return "".join(out)


def _select(imap, mailbox: str, readonly: bool = True):
    typ, data = imap.select(_imap_utf7(mailbox or "INBOX"), readonly=readonly)
    if typ != "OK":
        raise CliError(f"打开文件夹 {mailbox!r} 失败：{data!r}")


def _decode_header(value: str) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _addr_list(value: str) -> str:
    if not value:
        return ""
    try:
        pairs = getaddresses([value])
    except Exception:
        return value
    return ", ".join(name or addr for name, addr in pairs if addr)


def _fmt_date(value: str) -> str:
    if not value:
        return ""
    try:
        return parsedate_to_datetime(value).astimezone().strftime("%Y-%m-%d %H:%M")
    except Exception:
        return value.strip()[:31]


def _html_to_text(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style)\b.*?>.*?</\1>", " ", raw)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|tr|li|h[1-6])>", "\n", text)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = html_mod.unescape(text)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def _find_body_text(msg) -> str:
    """MIME 树里取正文：优先 text/plain，退化到 text/html（剥标签）。"""
    plain, rich = [], []

    def walk(part):
        if part.get_content_disposition() == "attachment":
            return
        if part.is_multipart():
            for child in part.get_payload():
                walk(child)
            return
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            return
        try:
            payload = part.get_payload(decode=True)
            charset = part.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace") if payload else ""
        except Exception:
            text = str(part.get_payload())
        if ctype == "text/plain":
            plain.append(text)
        else:
            rich.append(_html_to_text(text))

    walk(msg)
    body = "\n".join(t for t in plain if t.strip())
    if not body:
        body = "\n".join(t for t in rich if t.strip())
    # 只去首尾空行，行尾空格是正文的一部分，不能 strip 掉
    return body.strip("\r\n") or "(此邮件没有可显示的文本正文)"


def _iter_attachments(msg):
    """yield (filename, bytes)。带文件名、非多部分、且不是正文 text 的部件都算附件。"""
    for part in msg.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        if not filename:
            continue
        disp = part.get_content_disposition()
        if disp != "attachment" and part.get_content_maintype() == "text":
            continue  # 没有 disposition 的 text/* 视为正文
        data = part.get_payload(decode=True)
        if data is None:
            continue
        yield _decode_header(filename), data


def _sanitize(name: str) -> str:
    name = os.path.basename(name.replace("\\", "/")) or "attachment.bin"
    name = "".join("_" if (ch in ':*?"<>|' or ord(ch) < 32) else ch for ch in name)
    name = name.strip().strip(".")  # 去掉首尾的点和空格，避免隐藏文件 / 尾部点
    return name or "attachment.bin"


def _unique_path(outdir: str, name: str) -> str:
    base, ext = os.path.splitext(name)
    candidate = os.path.join(outdir, name)
    i = 1
    while os.path.exists(candidate):
        candidate = os.path.join(outdir, f"{base}-{i}{ext}")
        i += 1
    return candidate


def _save_attachments(atts, outdir: str) -> list:
    os.makedirs(outdir, exist_ok=True)
    saved = []
    for filename, data in atts:
        path = _unique_path(outdir, _sanitize(filename))
        with open(path, "wb") as f:
            f.write(data)
        saved.append(path)
    return saved


def _first_payload(data):
    """从 imaplib fetch 返回值里取出邮件的原始字节。"""
    if not data:
        return None
    for item in data:
        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], (bytes, bytearray)):
            return bytes(item[1])
    return None


def _fetch_message(imap, key: str, by_uid: bool, peek: bool = True) -> bytes:
    query = "(BODY.PEEK[])" if peek else "(RFC822)"
    try:
        if by_uid:
            typ, data = imap.uid("fetch", key, query)
        else:
            typ, data = imap.fetch(key, query)
    except imaplib.IMAP4.error as e:
        raise CliError(f"取信失败 key={key}：{e}")
    raw = _first_payload(data)
    if typ != "OK" or raw is None:
        raise CliError(f"取信失败 key={key}：{typ} {data!r}")
    return raw


def _resolve_key(args):
    """返回 (key, by_uid)。--uid 优先，--seq 次之，都没给就报错。"""
    if args.uid and args.seq:
        raise CliError("--uid 与 --seq 只能二选一")
    if args.uid:
        return args.uid, True
    if args.seq:
        return args.seq, False
    raise CliError("需要用 --uid 或 --seq 指定一封邮件")


def _cmd_list(args, eff) -> int:
    imap = _connect_imap(eff)
    try:
        _select(imap, args.mailbox, readonly=True)
        typ, data = imap.uid("search", None, "ALL")
        if typ != "OK":
            raise CliError(f"搜索失败：{data!r}")
        uids = (data[0] or b"").split()
        if not uids:
            print(f"(文件夹 {args.mailbox} 是空的)")
            return 0
        limit = int(args.limit)
        selected = uids[-limit:] if limit > 0 else uids
        if args.uids:
            for uid in reversed(selected):
                print(uid.decode())
            return 0
        print(f"mailbox={args.mailbox} 共 {len(uids)} 封，显示最近 {len(selected)} 封：")
        for uid in reversed(selected):
            typ, data = imap.uid(
                "fetch", uid.decode(), "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            raw = _first_payload(data)
            if typ != "OK" or raw is None:
                continue
            msg = message_from_bytes(raw)
            print(f"UID={uid.decode():>8} | {_fmt_date(msg.get('Date', '')):17} | "
                  f"{_addr_list(msg.get('From'))[:34]:34} | "
                  f"{_decode_header(msg.get('Subject') or '(无主题)')}")
    finally:
        imap.logout()
    return 0


def _cmd_read(args, eff) -> int:
    key, by_uid = _resolve_key(args)
    imap = _connect_imap(eff)
    try:
        _select(imap, args.mailbox, readonly=True)
        msg = message_from_bytes(_fetch_message(imap, key, by_uid))
        print("=" * 72)
        print(f"Subject  : {_decode_header(msg.get('Subject') or '(无主题)')}")
        print(f"From     : {_addr_list(msg.get('From'))}")
        print(f"To       : {_addr_list(msg.get('To'))}")
        if msg.get("Cc"):
            print(f"Cc       : {_addr_list(msg.get('Cc'))}")
        print(f"Date     : {_fmt_date(msg.get('Date', ''))}")
        print(f"MessageID: {msg.get('Message-ID', '')}")
        print("=" * 72)
        print(_find_body_text(msg))
        atts = list(_iter_attachments(msg))
        if atts:
            print("\n" + "-" * 72)
            print(f"附件 {len(atts)} 个：")
            for filename, data in atts:
                print(f"  - {filename}  ({len(data)} bytes)")
        if args.attach_dir:
            saved = _save_attachments(atts, args.attach_dir)
            print(f"\n已保存 {len(saved)} 个附件到 {args.attach_dir}:")
            for path in saved:
                print(f"  - {path}")
    finally:
        imap.logout()
    return 0


def _cmd_download(args, eff) -> int:
    key, by_uid = _resolve_key(args)
    imap = _connect_imap(eff)
    try:
        _select(imap, args.mailbox, readonly=True)
        msg = message_from_bytes(_fetch_message(imap, key, by_uid))
        atts = list(_iter_attachments(msg))
        if not atts:
            print("这封邮件没有附件")
            return 0
        saved = _save_attachments(atts, args.outdir)
        print(f"下载 {len(saved)} 个附件到 {args.outdir}:")
        for path in saved:
            print(f"  - {path}")
    finally:
        imap.logout()
    return 0


# ---------------------------------------------------------------- smtp
def _connect_smtp(eff):
    host = eff.get("smtp_host")
    user = eff.get("user")
    pw = eff.get("password")
    if not host or not user or not pw:
        raise CliError("缺少 smtp_host / user / password，无法发送")
    port = int(eff.get("smtp_port", 465))
    use_ssl = bool(eff.get("ssl", True))
    use_starttls = bool(eff.get("smtp_starttls", True))
    try:
        if use_ssl:
            session = smtplib.SMTP_SSL(host, port, timeout=30)
        else:
            session = smtplib.SMTP(host, port, timeout=30)
            session.ehlo()
            if use_starttls:
                session.starttls()
                session.ehlo()
        session.login(user, pw)
    except (smtplib.SMTPException, OSError) as e:
        raise CliError(f"SMTP 连接/登录失败（{host}:{port}）：{e}")
    return session


def _guess_type(path: str):
    ctype, _ = mimetypes.guess_type(path)
    if ctype:
        main, _, sub = ctype.partition("/")
        return main or "application", sub or "octet-stream"
    return "application", "octet-stream"


def _cmd_send(args, eff) -> int:
    to = list(args.to)
    cc = list(args.cc or [])
    subject = args.subject or "(无主题)"
    if args.body_file:
        if not os.path.exists(args.body_file):
            raise CliError(f"正文文件不存在：{args.body_file}")
        with open(args.body_file, "r", encoding="utf-8") as f:
            body = f.read()
    else:
        body = args.body or ""

    em = EmailMessage()
    em["From"] = eff.get("from_addr") or eff.get("user")
    em["To"] = ", ".join(to)
    if cc:
        em["Cc"] = ", ".join(cc)
    em["Subject"] = subject
    em["Date"] = formatdate(localtime=True)
    if args.reply_to:
        em["Reply-To"] = args.reply_to
    em.set_content(body or "(空正文)", charset="utf-8")

    attached = 0
    for path in args.attach or []:
        if args.body_file and os.path.abspath(path) == os.path.abspath(args.body_file):
            print(f"提示: {path} 已作为正文，跳过重复附件", file=sys.stderr)
            continue
        if not os.path.exists(path):
            print(f"警告: 附件不存在，跳过: {path}", file=sys.stderr)
            continue
        with open(path, "rb") as f:
            data = f.read()
        maintype, subtype = _guess_type(path)
        em.add_attachment(data, maintype=maintype, subtype=subtype,
                          filename=os.path.basename(path))
        attached += 1

    session = _connect_smtp(eff)
    recipients = to + cc
    try:
        session.send_message(em, from_addr=em["From"], to_addrs=recipients)
    except (smtplib.SMTPException, OSError) as e:
        raise CliError(f"发送失败：{e}")
    finally:
        try:
            session.quit()
        except Exception:
            pass
    print(f"已发送至 {', '.join(recipients)}（主题: {subject}，附件 {attached} 个）")
    return 0


# ---------------------------------------------------------------- test
def _cmd_test(args, eff) -> int:
    ok = True
    if args.all or args.imap or not (args.all or args.imap or args.smtp):
        try:
            imap = _connect_imap(eff)
            try:
                _select(imap, "INBOX", readonly=True)
                print(f"IMAP OK  : {eff.get('imap_host')}:{eff.get('imap_port')} -> INBOX")
            finally:
                imap.logout()
        except CliError as e:
            print(f"IMAP 失败: {e}", file=sys.stderr)
            ok = False
    if args.all or args.smtp or not (args.all or args.imap or args.smtp):
        try:
            session = _connect_smtp(eff)
            session.quit()
            if eff.get("ssl", True):
                proto = "SSL"
            elif eff.get("smtp_starttls", True):
                proto = "STARTTLS"
            else:
                proto = "plain"
            print(f"SMTP OK  : {eff.get('smtp_host')}:{eff.get('smtp_port')} ({proto})")
        except CliError as e:
            print(f"SMTP 失败: {e}", file=sys.stderr)
            ok = False
    return 0 if ok else 1


# ---------------------------------------------------------------- cli
def _add_mailbox(parser):
    parser.add_argument("--mailbox", default="INBOX", help="邮箱文件夹，默认 INBOX")


def _add_key(parser):
    parser.add_argument("--uid", help="按 UID 取信（推荐，稳定）")
    parser.add_argument("--seq", help="按序号取信（会随邮箱变化）")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mailcli",
        description="极简邮箱命令行工具：list / read / download / send / test / config（纯标准库）",
        epilog="文档与示例见 https://github.com/wjj-8283/mailcli",
    )
    parser.add_argument("--version", action="version", version=f"mailcli {__version__}")
    parser.add_argument("--config", help="配置文件路径，默认 ~/.mailcli.json")

    sub = parser.add_subparsers(dest="cmd", required=True)

    cfg = sub.add_parser("config", help="查看 / 写入连接配置")
    cfg_sub = cfg.add_subparsers(dest="subcmd")
    cfg_sub.add_parser("show", help="显示当前配置（密码打码）")
    cfg_sub.add_parser("path", help="打印配置文件路径")
    preset = cfg_sub.add_parser("preset", help="套用邮箱预设")
    preset.add_argument("provider", choices=list(PRESETS))
    st = cfg_sub.add_parser("set", help="设置一个配置项")
    st.add_argument("key", choices=CONFIG_KEYS)
    st.add_argument("value", nargs="?", help="值；password 省略则交互式输入")
    us = cfg_sub.add_parser("unset", help="移除一个配置项")
    us.add_argument("key", choices=CONFIG_KEYS)

    p_list = sub.add_parser("list", help="列出最近的邮件")
    _add_mailbox(p_list)
    p_list.add_argument("--limit", default=10, help="显示条数，默认 10")
    p_list.add_argument("--uids", action="store_true", help="只输出 UID，每行一个（方便脚本）")

    p_read = sub.add_parser("read", help="读取一封邮件正文")
    _add_key(p_read)
    _add_mailbox(p_read)
    p_read.add_argument("--attach-dir", help="附件保存目录（给了才下载）")

    p_dl = sub.add_parser("download", help="下载一封邮件的附件")
    _add_key(p_dl)
    _add_mailbox(p_dl)
    p_dl.add_argument("--outdir", required=True, help="附件保存目录")

    p_send = sub.add_parser("send", help="发送一封邮件")
    p_send.add_argument("--to", nargs="+", required=True, help="收件人，可多个")
    p_send.add_argument("--cc", nargs="+", default=[], help="抄送，可多个")
    p_send.add_argument("--subject", default="", help="主题")
    p_send.add_argument("--body", default="", help="正文（短文本）")
    p_send.add_argument("--body-file", help="从文件读正文（长文本、UTF-8）")
    p_send.add_argument("--attach", action="append", default=[], help="附件，可重复")
    p_send.add_argument("--reply-to")

    p_test = sub.add_parser("test", help="检测 IMAP / SMTP 连接")
    group = p_test.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="IMAP + SMTP 都测（默认行为）")
    group.add_argument("--imap", action="store_true", help="只测 IMAP")
    group.add_argument("--smtp", action="store_true", help="只测 SMTP")

    return parser


def main(argv=None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        path = config_path(args.config)
        if args.cmd == "config":
            return _cmd_config(args, path)
        eff = _effective_cfg(_load_config(path))
        return {
            "list": _cmd_list,
            "read": _cmd_read,
            "download": _cmd_download,
            "send": _cmd_send,
            "test": _cmd_test,
        }[args.cmd](args, eff)
    except CliError as e:
        print(f"错误: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\n已中断", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
