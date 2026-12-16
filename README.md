# HeimdallOS Slack invitation

[heimdallos.github.io/slack](https://heimdallos.github.io/slack/) is the permanent link to the HeimdallOS Slack workspace. It forwards visitors to the current invitation, which maintainers replace every month.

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

On the free Slack plan, an invitation link works for at most 400 people, and anyone who finds an old link in a chat or a search engine can still use it. So we share only the permanent page, create each invitation with a 30-day expiry, and replace it before it runs out.

## How it works

The `rotate-invite` workflow publishes the page with GitHub Pages from two repository variables: `INVITE_URL`, the current invitation, and `INVITE_SET_AT`, the date it was created. It runs every day and when the variables change, and once the invitation is 25 days old it opens an issue called "Replace the Slack invitation".

Slack has no public API for invitation links on the free plan, and the calls that the Slack web client makes do not work outside the browser: Chrome binds the Slack session cookie to the computer it was issued on, and Slack refuses a copied cookie with `dbsc_cookie_invalid`, from GitHub runners and from our own servers alike. So a maintainer replaces the link by hand:

1. In Slack, open **Invite people** → **Invitation link** → the arrow next to **Copy** → **Edit settings**, choose **Deactivate link**, and copy the new link that Slack shows. Its expiry should be 30 days.
2. Store it and the date:

   ```sh
   gh variable set INVITE_URL -R HeimdallOS/slack --body "https://join.slack.com/t/heimdallos/shared_invite/..."
   gh variable set INVITE_SET_AT -R HeimdallOS/slack --body "$(date -u +%F)"
   gh workflow run rotate-invite -R HeimdallOS/slack
   ```

3. Open https://heimdallos.github.io/slack/ and check that it leads to the new invitation, then close the issue.

## License

Apache License 2.0, see [LICENSE](LICENSE).
