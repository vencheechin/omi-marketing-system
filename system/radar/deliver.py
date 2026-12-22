"""Push the digest: email (SMTP), Slack and Lark/Feishu webhooks. Credentials come from env vars."""
import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests

log = logging.getLogger(__name__)


def send_email(cfg, subject, html, text):
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, os.environ["SMTP_FROM"], ", ".join(cfg["to"])
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", 587))) as s:
        s.starttls()
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(msg)


def send_slack(text):
    requests.post(os.environ["SLACK_WEBHOOK_URL"], json={"text": text}, timeout=30).raise_for_status()


def send_lark(text):
    requests.post(os.environ["LARK_WEBHOOK_URL"], json={"msg_type": "text", "content": {"text": text}},
                  timeout=30).raise_for_status()


def deliver(cfg: dict, subject: str, html: str, text: str):
    d = cfg["delivery"]
    for name, on, fn in (("email", d["email"]["enabled"], lambda: send_email(d["email"], subject, html, text)),
                         ("slack", d["slack"]["enabled"], lambda: send_slack(text)),
                         ("lark", d["lark"]["enabled"], lambda: send_lark(text))):
        if not on:
            continue
        try:
            fn()
            log.info("sent via %s", name)
        except Exception as e:
            log.error("delivery via %s failed: %s", name, e)
