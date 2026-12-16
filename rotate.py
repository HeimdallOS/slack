#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright The HeimdallOS Authors.
"""Publish the invitation to the HeimdallOS Slack workspace.

Slack does not let a free workspace manage invitation links through an API,
and the web client calls cannot be made outside the browser: Chrome binds the
session cookie to the device, and Slack refuses a copied one
(dbsc_cookie_invalid). So a maintainer creates the link in Slack and stores it in the
INVITE_URL repository variable, with the date in INVITE_SET_AT
(YYYY-MM-DD). This script publishes it and reports when it is due for
replacement.

Commands:

  rotate.py publish <dir>   write <dir>/index.html and invite.json for INVITE_URL
  rotate.py due             exit 1 if the link was set ROTATE_AFTER_DAYS ago or more

Only the Python standard library is used.
"""

import datetime
import html
import json
import os
import sys
import time

PAGE_URL = os.environ.get("PAGE_URL", "https://heimdallos.github.io/slack/")
# Links are created in Slack with a 30-day expiry; replace them well before that.
ROTATE_AFTER_DAYS = int(os.environ.get("ROTATE_AFTER_DAYS", "25"))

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


def invite_url() -> str:
    url = os.environ.get("INVITE_URL", "").strip()
    if not url.startswith("https://join.slack.com/"):
        sys.exit("error: INVITE_URL is not set to a join.slack.com link")
    return url


def set_at() -> datetime.date:
    value = os.environ.get("INVITE_SET_AT", "").strip()
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        sys.exit("error: INVITE_SET_AT is not a date (YYYY-MM-DD)")


def publish(directory: str) -> None:
    write_page(directory, {"url": invite_url(), "date_create": int(datetime.datetime.combine(
        set_at(), datetime.time(), datetime.timezone.utc).timestamp())})


def due() -> None:
    age = (datetime.date.today() - set_at()).days
    if age >= ROTATE_AFTER_DAYS:
        sys.exit(f"error: the invitation was set {age} days ago; replace it (see the README)")
    print(f"ok: the invitation was set {age} days ago", file=sys.stderr)


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "publish":
        publish(argv[2])
    elif len(argv) == 2 and argv[1] == "due":
        due()
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
