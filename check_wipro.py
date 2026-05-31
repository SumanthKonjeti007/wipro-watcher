#!/usr/bin/env python3
"""Wipro / Citi / Securitas BGV mail watcher (stdlib only)."""
import email, imaplib, os, sys, urllib.parse, urllib.request
from email.header import decode_header, make_header

IMAP_HOST = "imap.gmail.com"
ALERTED_KEYWORD = "WiproAlerted"
DEFAULT_DOMAINS = "wipro.com,citi.com,securitas-india.com"

def env(name, required=True, default=None):
    val = os.environ.get(name, default)
    if required and not val:
        sys.exit(f"Missing required environment variable: {name}")
    return val

def decode(value):
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value

def send_emergency_alert(user_key, api_token, title, message):
    data = urllib.parse.urlencode({
        "token": api_token, "user": user_key, "title": title, "message": message,
        "priority": 2, "retry": 60, "expire": 3600, "sound": "persistent",
    }).encode()
    req = urllib.request.Request("https://api.pushover.net/1/messages.json", data=data)
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status != 200:
            raise RuntimeError(f"Pushover returned HTTP {resp.status}")
    print("Pushover emergency alert sent.")

def main():
    gmail_addr = env("GMAIL_ADDRESS")
    gmail_pw = env("GMAIL_APP_PASSWORD")
    user_key = env("PUSHOVER_USER_KEY")
    api_token = env("PUSHOVER_API_TOKEN")
    domains = [d.strip().lower() for d in
               env("SENDER_DOMAINS", required=False, default=DEFAULT_DOMAINS).split(",") if d.strip()]

    imap = imaplib.IMAP4_SSL(IMAP_HOST)
    imap.login(gmail_addr, gmail_pw)
    imap.select("INBOX")

    candidate_uids = set()
    for domain in domains:
        typ, data = imap.uid("SEARCH", None, "UNSEEN", "FROM", domain)
        if typ == "OK" and data and data[0]:
            candidate_uids.update(data[0].split())

    new_hits = []
    for uid in sorted(candidate_uids):
        typ, data = imap.uid("FETCH", uid,
                             "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        if typ != "OK" or not data or data[0] is None:
            continue
        flags, header_bytes = b"", b""
        for part in data:
            if isinstance(part, tuple):
                flags += part[0]; header_bytes += part[1]
            elif isinstance(part, bytes):
                flags += part
        if ALERTED_KEYWORD.encode() in flags:
            continue
        msg = email.message_from_bytes(header_bytes)
        new_hits.append({"uid": uid, "from": decode(msg.get("From")),
                         "subject": decode(msg.get("Subject"))})

    if not new_hits:
        print("No new BGV/Wipro mail."); imap.logout(); return

    if len(new_hits) == 1:
        h = new_hits[0]
        title = "Wipro/BGV mail"
        message = f"From: {h['from']}\nSubject: {h['subject']}"
    else:
        latest = new_hits[-1]
        title = f"{len(new_hits)} new Wipro/BGV emails"
        message = f"Latest from: {latest['from']}\nSubject: {latest['subject']}"

    send_emergency_alert(user_key, api_token, title, message)
    for h in new_hits:
        imap.uid("STORE", h["uid"], "+FLAGS", f"({ALERTED_KEYWORD})")
    imap.logout()
    print(f"Alerted on {len(new_hits)} message(s).")

if __name__ == "__main__":
    main()
