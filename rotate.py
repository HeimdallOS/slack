#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Keep a fresh invite link to the HeimdallOS Slack workspace.

The free Slack plan has no public API for shared invite links, so this script
uses the same calls as the Slack web client, signed in with an admin's session
cookie (the `d` cookie, passed in SLACK_D_COOKIE):

  users.sharedInvites.list        the current link and how many people joined
  users.admin.createSharedInvite  a new link
  users.sharedInvites.revoke      turns an old link off

Commands:

  rotate.py publish <dir>   create a new link if the current one is due for
                            rotation, write <dir>/index.html and invite.json,
                            and print the code of the link to revoke after the
                            page is deployed (empty if nothing to revoke)
  rotate.py revoke <code>   turn the given link off
                            (without SLACK_D_COOKIE, the INVITE_URL variable is
                            published as it is, with no rotation)
  rotate.py check <url>     exit 1 unless the page at <url> leads to the live link
  rotate.py due -           without SLACK_D_COOKIE: exit 1 once the INVITE_URL
                            link, set on INVITE_SET_AT (YYYY-MM-DD), is
                            MANUAL_ROTATE_AFTER_DAYS old and must be replaced by hand

Slack refuses these calls from GitHub-hosted runners (HTTP 403), so the
workflow runs on the HeimdallOS self-hosted runners.

Only the Python standard library is used.
"""

import datetime
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

WORKSPACE = os.environ.get("SLACK_WORKSPACE", "heimdallos")
TEAM_ID = os.environ.get("SLACK_TEAM_ID", "T0CTBV7TU3B")
PAGE_URL = os.environ.get("PAGE_URL", "https://heimdallos.github.io/slack/")

# A link is replaced when it is this old, when this many people have joined
# through it (Slack stops a link after 400), or when it expires this soon.
ROTATE_AFTER_DAYS = int(os.environ.get("ROTATE_AFTER_DAYS", "7"))
ROTATE_AT_SIGNUPS = int(os.environ.get("ROTATE_AT_SIGNUPS", "300"))
ROTATE_BEFORE_EXPIRY_DAYS = int(os.environ.get("ROTATE_BEFORE_EXPIRY_DAYS", "5"))
EXPIRATION_DAYS = os.environ.get("EXPIRATION_DAYS", "30")
MAX_SIGNUPS = os.environ.get("MAX_SIGNUPS", "400")
MANUAL_ROTATE_AFTER_DAYS = int(os.environ.get("MANUAL_ROTATE_AFTER_DAYS", "25"))

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
DAY = 86400


class SlackError(Exception):
    pass


def cookie() -> str:
    value = os.environ.get("SLACK_D_COOKIE", "").strip()
    if not value:
        raise SlackError("SLACK_D_COOKIE is not set")
    if value.startswith("d="):
        value = value[2:]
    # the cookie must be URL-encoded in the header; DevTools shows it encoded already
    if "%" not in value:
        value = urllib.parse.quote(value, safe="")
    return value


def request(url: str, data: dict | None = None, origin: str | None = None) -> str:
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body)
    if origin:
        req.add_header("Origin", origin)
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
    req.add_header("Cookie", f"d={cookie()}")
    req.add_header("User-Agent", USER_AGENT)
    req.add_header("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
    req.add_header("Accept-Language", "en-US,en;q=0.9")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        snippet = err.read(300).decode("utf-8", errors="replace")
        snippet = re.sub(r"xox[a-z]-[A-Za-z0-9%._-]+", "xox?-…", " ".join(snippet.split()))
        raise SlackError(f"{url.split('?')[0]}: HTTP {err.code}: {snippet[:200]}") from None


TOKEN_PAGES = (
    f"https://{WORKSPACE}.slack.com/",
    f"https://{WORKSPACE}.slack.com/customize/emoji",
    f"https://app.slack.com/client/{TEAM_ID}",
    f"https://{WORKSPACE}.slack.com/ssb/redirect",
)


def session_token() -> str:
    """Read the web client token (xoxc-...) from a workspace page."""
    match = None
    for url in TOKEN_PAGES:
        try:
            page = request(url)
        except SlackError as err:
            print(f"{err}", file=sys.stderr)
            continue
        match = re.search(r'"api_token"\s*:\s*"(xoxc-[^"]+)"', page)
        print(f"{url}: {len(page)} bytes, token {'found' if match else 'not found'}", file=sys.stderr)
        if match:
            break
    if not match:
        raise SlackError(
            "no session token on the workspace page: the cookie in SLACK_D_COOKIE "
            "has expired or belongs to someone who is not a member of the workspace"
        )
    return match.group(1)


API_HOSTS = (f"https://{WORKSPACE}.slack.com", "https://slack.com", "https://app.slack.com")
_api_host = None


def call(token: str, method: str, **params) -> dict:
    """Call a web client method, trying the hosts the web client uses until one answers."""
    global _api_host
    data = {"token": token, **params}
    raw = None
    for host in ([_api_host] if _api_host else API_HOSTS):
        try:
            raw = request(f"{host}/api/{method}", data, origin="https://app.slack.com")
        except SlackError as err:
            print(f"{err}", file=sys.stderr)
            continue
        _api_host = host
        break
    if raw is None:
        raise SlackError(f"{method}: no API host accepted the call")
    result = json.loads(raw)
    if not result.get("ok"):
        raise SlackError(f"{method}: {result.get('error', 'unknown error')}")
    return result


def current_invite(token: str) -> dict | None:
    result = call(token, "users.sharedInvites.list", mode="last_active_for_user", team_id=TEAM_ID)
    now = time.time()
    live = [
        inv
        for inv in result.get("invites", [])
        if not inv.get("date_delete")
        and (not inv.get("date_expire") or inv["date_expire"] > now)
        and inv.get("num_signups", 0) < inv.get("max_signups", 400)
    ]
    return max(live, key=lambda inv: inv.get("date_create", 0)) if live else None


def rotation_reason(inv: dict | None) -> str | None:
    if inv is None:
        return "there is no working link"
    now = time.time()
    age_days = (now - inv.get("date_create", now)) / DAY
    if age_days >= ROTATE_AFTER_DAYS:
        return f"the link is {age_days:.1f} days old"
    if inv.get("num_signups", 0) >= ROTATE_AT_SIGNUPS:
        return f"{inv['num_signups']} people joined through the link"
    expire = inv.get("date_expire") or 0
    if expire and (expire - now) / DAY <= ROTATE_BEFORE_EXPIRY_DAYS:
        return "the link expires soon"
    return None


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Join HeimdallOS on Slack</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0; url={url}">
<link rel="canonical" href="{url}">
<style>
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 36rem; margin: 4rem auto; padding: 0 1rem; color: #1d1c1d; }}
a {{ color: #1264a3; }}
</style>
</head>
<body>
<h1>Join HeimdallOS on Slack</h1>
<p>You are being taken to the invitation page of the HeimdallOS Slack workspace.
If nothing happens, <a href="{url}">open the invitation</a>.</p>
<p>The link changes every few days, so share this page,
<a href="{page}">{page}</a>, and not the invitation itself.</p>
<script>location.replace({url_js});</script>
</body>
</html>
"""


def write_page(directory: str, inv: dict) -> None:
    os.makedirs(directory, exist_ok=True)
    url = inv["url"]
    with open(os.path.join(directory, "index.html"), "w", encoding="utf-8") as f:
        f.write(PAGE.format(url=html.escape(url, quote=True), page=html.escape(PAGE_URL), url_js=json.dumps(url)))
    info = {
        "url": url,
        "created": inv.get("date_create"),
        "expires": inv.get("date_expire") or None,
        "updated": int(time.time()),
    }
    with open(os.path.join(directory, "invite.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2)
        f.write("\n")


def publish(directory: str) -> None:
    fallback = os.environ.get("INVITE_URL", "").strip()
    if not os.environ.get("SLACK_D_COOKIE", "").strip() and fallback:
        # no admin session yet: publish the link set by hand, without rotating it
        print("SLACK_D_COOKIE is not set: publishing INVITE_URL without rotation", file=sys.stderr)
        write_page(directory, {"url": fallback, "date_create": set_at_timestamp()})
        print("")
        return
    token = session_token()
    inv = current_invite(token)
    old_code = ""
    reason = rotation_reason(inv)
    if reason or os.environ.get("FORCE_ROTATE") == "true":
        print(f"rotating: {reason or 'requested by hand'}", file=sys.stderr)
        new = call(token, "users.admin.createSharedInvite", expiration=EXPIRATION_DAYS, max_signups=MAX_SIGNUPS)
        if inv and inv["code"] != new["code"]:
            old_code = inv["code"]
        inv = {
            "code": new["code"],
            "url": new["url"],
            "date_create": int(time.time()),
            "date_expire": new.get("date_expire"),
            "num_signups": 0,
        }
    else:
        print(f"keeping the current link: {inv['num_signups']} signups", file=sys.stderr)
    write_page(directory, inv)
    print(old_code)


def set_at() -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(os.environ.get("INVITE_SET_AT", "").strip())
    except ValueError:
        return None


def set_at_timestamp() -> int | None:
    day = set_at()
    if day is None:
        return None
    return int(datetime.datetime.combine(day, datetime.time(), datetime.timezone.utc).timestamp())


def due(_: str) -> None:
    day = set_at()
    if day is None:
        raise SlackError("INVITE_SET_AT is not a date (YYYY-MM-DD)")
    age = (datetime.date.today() - day).days
    if age >= MANUAL_ROTATE_AFTER_DAYS:
        raise SlackError(f"the invitation was set {age} days ago; replace it (see the README)")
    print(f"ok: the invitation was set {age} days ago", file=sys.stderr)


def revoke(code: str) -> None:
    if not code:
        return
    token = session_token()
    call(token, "users.sharedInvites.revoke", code=code)
    print(f"revoked {code[:8]}…", file=sys.stderr)


def check(page_url: str) -> None:
    """Make sure the published page leads to the invitation that Slack reports as live.

    join.slack.com answers HTTP 403 to clients without a browser session, for
    working and revoked links alike, so the link is checked through the API.
    """
    req = urllib.request.Request(
        page_url.rstrip("/") + f"/invite.json?t={int(time.time())}", headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        published = json.load(resp)["url"]
    inv = current_invite(session_token())
    if inv is None or inv["url"] != published:
        raise SlackError("the published invitation is not the live one yet")
    print(f"ok: {inv['num_signups']} of {inv['max_signups']} signups used", file=sys.stderr)


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in {"publish", "revoke", "check", "due"}:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        {"publish": publish, "revoke": revoke, "check": check, "due": due}[argv[1]](argv[2])
    except SlackError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
