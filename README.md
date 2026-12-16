# HeimdallOS Slack invitation

[heimdallos.github.io/slack](https://heimdallos.github.io/slack/) is the permanent link to the HeimdallOS Slack workspace. It forwards visitors to the current invitation, which this repository replaces every few days.

The workspace is in English and has these channels:

| Channel | What it is for |
|---|---|
| `#announcements` | Releases, security notices and meeting news; only maintainers post here |
| `#general` | General discussion about HeimdallOS |
| `#help` | Questions about installing, upgrading and running HeimdallOS |
| `#development` | Pull requests, design questions, CI and releases |
| `#community-meeting` | The weekly community meeting on Tuesdays |
| `#off-topic` | Everything else |

## Why the invitation changes

On the free Slack plan, an invitation link works for at most 400 people, and anyone who finds an old link in a chat or a search engine can still use it. The workflow in this repository therefore keeps one link alive at a time. Once a day it checks the current link and replaces it in any of these cases:

- the link is 7 days old;
- 300 people have joined through it;
- it expires within 5 days.

After the page points to the new link, the workflow turns the old one off. Each link is created to expire after 30 days, so a link that the workflow fails to replace still stops working on its own.

## How it works

The free plan has no public API for invitation links, so `rotate.py` uses the same calls as the Slack web client:

- `users.sharedInvites.list` returns the current link and how many people joined through it;
- `users.admin.createSharedInvite` creates a new link;
- `users.sharedInvites.revoke` turns an old link off.

The calls are signed in with the session cookie of a workspace admin, stored in the `SLACK_D_COOKIE` secret. Slack answers these calls with HTTP 403 when they come from GitHub-hosted runners, so the workflow runs on the HeimdallOS self-hosted runners (labels `self-hosted`, `heimdall`) in our own cluster. Until the secret is set, the workflow publishes the link from the `INVITE_URL` repository variable as it is and does not rotate it. The workflow publishes the page with GitHub Pages and opens an issue in this repository when a scheduled run fails.

To replace the link at once, run the `rotate-invite` workflow by hand with **Replace the invitation now** checked:

```sh
gh workflow run rotate-invite -R HeimdallOS/slack -f force=true
```

## Replacing the session cookie

The cookie stops working when the admin signs out of Slack in that browser, and in any case after about a year. When this happens, the scheduled run fails with `no session token on the workspace page`, and an issue appears in this repository. To replace the cookie:

1. Open https://app.slack.com in a browser where you are signed in to the HeimdallOS workspace as an admin.
2. Open the developer tools, go to **Application** → **Cookies** → `https://slack.com` (the cookie is set for the whole `.slack.com` domain), and copy the value of the `d` cookie (it starts with `xoxd-`).
3. Store it as the secret, pasting the value when asked:

   ```sh
   gh secret set SLACK_D_COOKIE -R HeimdallOS/slack
   ```

4. Run the workflow by hand to check it:

   ```sh
   gh workflow run rotate-invite -R HeimdallOS/slack
   ```

## Replacing the link by hand

Without the `SLACK_D_COOKIE` secret, the workflow publishes the link from the `INVITE_URL` repository variable as it is, and once the link set on `INVITE_SET_AT` is 25 days old it opens an issue called "Replace the Slack invitation". To replace the link:

1. In Slack, open **Invite people** → **Invitation link** → the arrow next to **Copy** → **Edit settings**, choose **Deactivate link**, and copy the new link that Slack shows.
2. Store it and the date, and publish the page:

   ```sh
   gh variable set INVITE_URL -R HeimdallOS/slack --body "https://join.slack.com/t/heimdallos/shared_invite/..."
   gh variable set INVITE_SET_AT -R HeimdallOS/slack --body "$(date -u +%F)"
   gh workflow run rotate-invite -R HeimdallOS/slack
   ```

## License

Apache License 2.0, see [LICENSE](LICENSE).
