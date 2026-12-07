# -*- coding: utf-8 -*-
"""通知通道：Windows toast / 企业微信·钉钉·飞书·Server酱·Telegram webhook / 邮件。"""
from __future__ import annotations

import json
import smtplib
import subprocess
import sys
import urllib.parse
import urllib.request
from email.header import Header
from email.mime.text import MIMEText

from .models import Hit

TOAST_PS = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$tpl = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$texts = $tpl.GetElementsByTagName('text')
$texts.Item(0).AppendChild($tpl.CreateTextNode($env:RADAR_TOAST_TITLE)) | Out-Null
$texts.Item(1).AppendChild($tpl.CreateTextNode($env:RADAR_TOAST_BODY)) | Out-Null
$toast = [Windows.UI.Notifications.ToastNotification]::new($tpl)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('团购雷达').Show($toast)
"""


def _line(hit: Hit) -> str:
    d = hit.deal
    star = f"⭐{hit.focus} " if hit.focus else ""
    plat = f" · {d.platform}" if d.platform else ""
    return f"{star}¥{d.price:g} {d.brand} {d.title}（{hit.reason_text()}{plat}）"


def summary_text(hits: list[Hit], max_items: int = 8) -> tuple[str, str]:
    hits = sorted(hits, key=lambda h: (-h.score, h.deal.price))
    if not hits:
        return "团购雷达", "本轮没有新的白菜价"
    first = hits[0]
    title = f"{first.deal.brand} ¥{first.deal.price:g}｜{len(hits)} 条白菜价"
    lines = [_line(h) for h in hits[:max_items]]
    if len(hits) > max_items:
        lines.append(f"…另有 {len(hits) - max_items} 条见报告")
    return title[:60], "\n".join(lines)


# ---------------------------------------------------------------- 通道

def send_toast(title: str, body: str) -> bool:
    try:
        import os
        env = dict(os.environ)
        env["RADAR_TOAST_TITLE"] = title
        env["RADAR_TOAST_BODY"] = body
        p = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", TOAST_PS],
            capture_output=True, timeout=30, env=env,
        )
        return p.returncode == 0
    except Exception:
        return False


def send_webhook(cfg: dict, title: str, body: str) -> bool:
    url = (cfg.get("url") or "").strip()
    if not url:
        return False
    kind = (cfg.get("type") or "wecom").lower()
    text = f"**{title}**\n\n{body}"
    payload = None
    headers = {"Content-Type": "application/json"}

    if kind in ("wecom", "qywx", "work"):
        payload = {"msgtype": "markdown", "markdown": {"content": text}}
    elif kind == "dingtalk":
        payload = {"msgtype": "markdown", "markdown": {"title": title, "text": text}}
    elif kind == "feishu":
        payload = {"msg_type": "text", "content": {"text": f"{title}\n{body}"}}
    elif kind in ("serverchan", "sct"):
        data = urllib.parse.urlencode({"title": title, "desp": text}).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        payload = data
    elif kind == "telegram":
        # url 形如 https://api.telegram.org/bot<TOKEN>/sendMessage，chat_id 放在 cfg 里
        payload = {"chat_id": cfg.get("chat_id"), "text": f"{title}\n{body}"}
    else:
        payload = {"title": title, "text": body}

    try:
        body_bytes = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
        req = urllib.request.Request(url, data=body_bytes, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return 200 <= resp.status < 300
    except Exception as e:  # noqa: BLE001
        print(f"[notify] webhook 失败: {e}", file=sys.stderr)
        return False


def send_email(cfg: dict, title: str, body: str) -> bool:
    if not cfg.get("user") or not cfg.get("password") or not cfg.get("to"):
        return False
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = Header(title, "utf-8")
    msg["From"] = cfg["user"]
    msg["To"] = cfg["to"]
    try:
        port = int(cfg.get("smtp_port", 465))
        if port == 465:
            s = smtplib.SMTP_SSL(cfg["smtp_host"], port, timeout=20)
        else:
            s = smtplib.SMTP(cfg["smtp_host"], port, timeout=20)
            s.starttls()
        s.login(cfg["user"], cfg["password"])
        s.sendmail(cfg["user"], [x.strip() for x in cfg["to"].split(",") if x.strip()], msg.as_string())
        s.quit()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"[notify] 邮件失败: {e}", file=sys.stderr)
        return False


def in_quiet_hours(cfg: dict, now=None) -> bool:
    """夜间免打扰，例如 [23, 7] 表示 23:00–07:00 不推送（仍然扫描、仍然写报告）。"""
    from datetime import datetime
    qh = (cfg.get("notify") or {}).get("quiet_hours") or []
    if not isinstance(qh, (list, tuple)) or len(qh) != 2:
        return False
    start, end = int(qh[0]), int(qh[1])
    h = (now or datetime.now()).hour
    if start == end:
        return False
    return (start <= h or h < end) if start > end else (start <= h < end)


def dispatch(hits: list[Hit], cfg: dict) -> dict:
    ncfg = cfg["notify"]
    title, body = summary_text(hits, int(ncfg.get("max_items", 8)))
    result = {}
    if ncfg.get("toast"):
        result["toast"] = send_toast(title, body)
    if (ncfg.get("webhook") or {}).get("enabled"):
        result["webhook"] = send_webhook(ncfg["webhook"], title, body)
    if (ncfg.get("email") or {}).get("enabled"):
        result["email"] = send_email(ncfg["email"], title, body)
    return result
