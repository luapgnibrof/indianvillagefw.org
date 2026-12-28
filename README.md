# Indian Village Community Association Website

**[indianvillagefw.org](https://indianvillagefw.org)**

A static website for the Historic Indian Village neighborhood in Waynedale, Fort Wayne, Indiana. Built with [Hugo](https://gohugo.io/) and hosted on GitHub Pages.

## Quick Start

### Prerequisites

- [Hugo Extended](https://gohugo.io/installation/) (v0.159+)
- [Git](https://git-scm.com/)

### Local Development

```bash
# Clone the repo
git clone git@github.com:luapgnibrof/indianvillagefw.org.git
cd indianvillagefw.org

# Start local dev server (includes future-dated posts)
hugo server --buildDrafts --buildFuture
```

Open http://localhost:1313 in your browser. Changes auto-reload.

### Preview with calendars

To include the public event and pickup feeds in your local build, install the
dependencies in `scripts/requirements.txt` in a virtual environment and run
`python scripts/calendar_sync.py` before starting Hugo. Generated feeds are
ignored by Git. The homepage uses Fort Wayne time and the next public event.
It omits the event row when the calendar is empty. Confirm the pickup dates,
navigation and both forms at phone width before deploying.

Use the Event category for dated announcements. They appear in the calendar
and remain accessible in the archive after they end. The three homepage news
headlines come from the most recent non-Event posts through the current time.
All posts are available at `/posts/`. The legacy `/page/N/` URLs still work.

## How to Add a New Post

1. Create a new Markdown file in `content/posts/`:

```bash
hugo new posts/2026-04-01-my-new-post.md
```

2. Edit the file with your content:

```markdown
---
title: "My New Post Title"
date: 2026-04-01T00:00:00-04:00
author: "Your Name"
categories: ["HOA"]
---

Your post content goes here. Use standard Markdown formatting.
```

3. Commit and push:

```bash
git add .
git commit -m "Add April 2026 post"
git push
```

The site will automatically rebuild and deploy within ~1 minute.

## How to Edit a Page

- **About Us**: Edit `content/about.md`
- **Local News Stories**: Edit `content/local-news.md`
- **Navigation menus**: Edit `hugo.toml` under `[menu]`
- **Resident resources**: Edit `hugo.toml` for navigation, `content/public-safety.md` for phone contacts and `themes/indianvillage/layouts/shortcodes/city-resources.html` for city links

## Categories

Posts should use one of these categories:

| Category | Use for |
|----------|---------|
| `HOA` | Board meeting minutes, bylaws, association announcements |
| `Financial` | Monthly financial reports |
| `Newsletter` | Monthly newsletters |
| `Event` | Community events, garage sales, parades, concerts |
| `Local News` | News stories about Indian Village from local media |

### IVCA Community Events

Add public events to **IVCA Community Events** in Fastmail. Set the time in Fort Wayne
local time, include the location and an end time, and use Repeat for recurring dates.
Edit or cancel individual occurrences in Fastmail. Use Markdown for separate news
stories and avoid entering the same upcoming event in both places.

The public full-details URL in `scripts/calendar_sync.py` is readable by anyone.
Keep personal details, invitees and board business on a different calendar.
If Fastmail rotates the link, update SOURCE. Residents can subscribe to
[calendar.ics](https://indianvillagefw.org/calendar.ics) by URL for automatic updates.
It contains Fastmail occurrences from the previous 366 days through the next
730 days. Historical Markdown announcements remain available separately.

Run from the repository root with Python 3.12 or newer:

```sh
python3 -m venv /tmp/ivca-calendar
source /tmp/ivca-calendar/bin/activate
python -m pip install -r scripts/requirements.txt
python -m unittest discover -s tests
python scripts/calendar_sync.py
hugo server --buildFuture
```

The generated JSON and ICS files are ignored by Git. Hugo alone still renders
legacy event posts. The homepage and Events page use the same cutoff.
Timed events expire at their end and all-day events at the next local midnight.
A failed fetch or invalid feed stops deployment, leaving the previous site live.
An empty valid calendar clears imported events. Check Actions for errors or run
the deploy workflow manually for urgent edits. GitHub may disable schedules after
60 days of repository inactivity. Re-enable the workflow in Actions if needed.

### Garbage and recycling

The [pickup calendar](https://indianvillagefw.org/events/#pickups) is a separate
subscription at `https://indianvillagefw.org/pickups.ics`. The same build produces
the pickup list for Events and the homepage. Keep these dates out of Fastmail so
they stay out of the community feed, featured events and Facebook drafts.

The scheduled Codex check looks for the next year's calendar on the city's
[Solid Waste](https://www.cityoffortwayne.in.gov/669/Solid-Waste) and
[Recycling](https://www.cityoffortwayne.in.gov/679/Fort-Wayne-Recycling) pages.
It uses web search because automated downloads from the GitHub runner returned
403. The check runs in the cloud and can submit a new calendar while the maintainer’s computer is off. GitHub handles validation
and publication independently once the calendar has been submitted.

The input is one file per year in `pickup-calendars/`. Use
[2027.json](pickup-calendars/2027.json) as the example for a manual submission.
Use the official document link, ordered Week A Fridays **before** any shifts,
marked holiday dates from the monthly grids and the separate service holiday
list from the calendar. Both date lists use MM-DD. Check all 12 months against
the city's original PDF. Never infer a new year from the previous year.

On submission, [Check Fort Wayne pickup calendar](.github/workflows/pickups.yml)
compares the marked dates with the holiday list, checks Week A continuity,
and matches all addresses in `data/section_addresses.json` against the
[city collection zones](https://garbagerecyclelookup.cityoffortwayne.org/).
It computes holiday shifts, tests the calendar, and commits only
`data/pickups.json` if the verified schedule extends coverage. The hourly
site build refreshes the existing subscription, Events page and homepage.
The action retries around New Year's and can also be run manually. A failed
check leaves published dates intact. Inspect the Actions log for a missing
calendar, unreadable maps, a route change, or a conflict with a published
year. When dates run out, the site points residents to the city lookup.

## Local Projects (`data/projects.yaml`)

The **Local Projects** page is driven by `data/projects.yaml`. Each project entry controls the status badge, latest update text, timeline, key dates, and links shown on that page. The page lists active and planned work before completed projects.

### Updating a project manually

Edit `data/projects.yaml` directly. Key fields:

| Field | Description |
|-------|-------------|
| `status` | Controls badge color: `active` (green), `planned` (blue), `completed` (grey) |
| `status_label` | Text shown in the badge, e.g. `"Under Construction"`, `"In Progress"`, `"Complete"` |
| `latest_update` | One-line summary on Local Projects |
| `updated` | Date of last update in `YYYY-MM-DD` format |
| `neighborhood_impact` | Longer description shown on the projects detail page |

### Automated project updates

Projects that have an `engage_url` pointing to an Engage Fort Wayne project page are checked weekly by the `check-projects` workflow (see [Automations](#automations)). When the script detects changed text on the page, it opens a pull request with the updated `latest_update` field for review before merging.

Projects without an `engage_url` (e.g. NIPSCO) must be updated manually.

## Automations

### Private correspondence index

The [private archive workflow](.github/workflows/ivca-archive.yml) runs hourly
on a GitHub-hosted runner. It searches Fastmail folders in read-only mode
using the watch settings held in private Files. It records potential matches
by message ID in a private index with the date, sender and subject.
Fastmail retains the messages and attachments. The workflow sends no mail
and writes no mailbox content to GitHub. Its only output file is the
index, which is checked after every write.

Keep the operations folder private and outside any Fastmail website. Configure
the repository secrets `FASTMAIL_USERNAME`, `FASTMAIL_APP_PASSWORD` (mail)
and `FASTMAIL_FILES_PASSWORD` (Files) separately. Keep all search settings,
mailbox data and reports out of the repository. Set an individual watch's
`enabled` field to false in the private settings file after final review.
A missing or outdated index is a reason to check the mailbox and workflow.
A match still needs review in Fastmail.

The public activity-log collections run as separate hosted tasks. The
authenticated portal, private group, final report reconciliation and ZIP+4
review still use the device.

### 1. Deploy (`hugo.yml`)
Runs hourly at minute 17, on each push to `main`, and manually. Tests and imports the Fastmail calendar. Fetches the latest Waynedale News RSS feed into `data/waynedale_feed.json` (falls back gracefully if the feed is unreachable), builds the Hugo site, and deploys to GitHub Pages. The build uses `--buildFuture` so future-dated posts (e.g. upcoming events) are always included.

### 2. Local News Fetcher (`fetch-news.yml`)
Runs daily at 8:13 a.m. Fort Wayne time and after changes to the news scanner.
Searches the last 60 days using Waynedale News WordPress search, its RSS feed
and Google News. Matches "Indian Village" in headlines, excerpts and supplied
article text, including lists. Google redirect resolution is optional.

Each batch opens a separate review PR. New posts lead with what happened in
Indian Village and add a practical detail or next step and a source link.
Recognized grant and route listings use templates to keep amounts and times
with the correct neighborhood. For other substantial stories the runner downloads
a checksum-pinned llama.cpp runtime and Qwen3-4B-Instruct-2507 model (about
2.5 GB) on demand. Inference runs locally without an API key. To enable this
locally on Ubuntu x64, set `NEWS_MODEL_DIR` to a dedicated empty directory.
Tests run without downloading the model.

Check every draft against its source before merging. Thin stories, failed
generation and rejected output are marked `draft: true` for manual writing.
The scanner checks existing posts, the URL history in
`.github/seen-articles.json` and markers in recent automated PRs, including closed
ones. Keep the markers in the PR description to prevent repeat suggestions.
No matches is a successful run. Source errors fail the workflow after any
available matches are queued. Run the tests with
`python -m unittest discover -s .github/scripts -p test_news.py`.

### 3. Project Updates (`check-projects.yml`)
Runs every **Wednesday at 9 AM Eastern**. Scrapes each project's Engage Fort Wayne page and compares the extracted text against the `latest_update` field in `data/projects.yaml`. If anything changed, it updates the file and opens a pull request. The PR description summarizes what changed on each project page.

### Required repo settings

For the PR-creating workflows to work, the repository needs:

- **Settings → Actions → General → Workflow permissions**: set to *Read and write permissions*
- **Allow GitHub Actions to create and approve pull requests**: checked

These are already configured. If workflows start failing with "not permitted to create pull requests", re-check these settings.

## Project Structure

```
.
├── content/
│   ├── _index.md              # Home page membership invitation
│   ├── about.md               # About Us page
│   ├── events.md              # Events page
│   ├── local-news.md          # Local News Stories page
│   ├── local-projects.md      # Local Projects page
│   └── posts/                 # All posts (news, minutes, financials, events)
├── data/
│   ├── projects.yaml          # Local projects data (manually maintained + auto-updated)
│   └── waynedale_feed.json    # Waynedale News headlines (auto-generated at build time)
├── themes/indianvillage/
│   ├── layouts/
│   │   ├── index.html         # Homepage template (weekly dates, news and walking tour)
│   │   ├── _default/          # Base templates (list, single, baseof)
│   │   ├── page/              # Per-page templates (events, projects, news, etc.)
│   │   └── partials/          # Reusable components (header, weekly summary, footer)
│   └── static/css/style.css   # Stylesheet
├── .github/
│   ├── scripts/
│   │   ├── fetch-news.py      # Local news fetcher script
│   │   └── check-projects.py  # Engage Fort Wayne project scraper
│   ├── workflows/
│   │   ├── hugo.yml           # Deploy on push
│   │   ├── fetch-news.yml     # Daily news automation
│   │   └── check-projects.yml # Weekly project update automation
│   ├── seen-articles.json     # Tracks already-processed news articles
│   └── pr-body*.md            # Auto-generated PR descriptions (gitignored)
└── hugo.toml                  # Site configuration
```

## Deployment

Deployment is automatic. Every push to `main` triggers the `hugo.yml` workflow which builds and deploys to GitHub Pages within ~1 minute.

Build status: https://github.com/luapgnibrof/indianvillagefw.org/actions

## Custom Domain Setup

To point `indianvillagefw.org` at this GitHub Pages site:

1. In GitHub repo settings > Pages, set custom domain to `indianvillagefw.org`
2. At your domain registrar, add DNS records:
   - `A` records pointing to GitHub's IPs: `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`
   - `CNAME` record: `www` -> `luapgnibrof.github.io`
3. Enable "Enforce HTTPS" in GitHub Pages settings

### Board Facebook drafts

The Board Facebook drafts workflow reads the public IVCA calendar daily at
8:23 a.m. Fort Wayne time. Seven days and one day before each event starts,
it emails board@indianvillagefw.org one plain-text message containing all the
posts due that day. The board reviews and posts them manually. No email goes
out on quiet days. Events added after a cutoff miss that reminder. Changes and
cancellations affect future drafts only. Review previously shared posts manually.

Configure [repository Actions secrets](https://github.com/luapgnibrof/indianvillagefw.org/settings/secrets/actions)
using a sending account authorized for association mail. A dedicated account is
preferable since a Fastmail mail app password can grant mailbox access.

- `FASTMAIL_USERNAME` is the full Fastmail login address used as the sender.
- `FASTMAIL_APP_PASSWORD` is a dedicated [app password](https://www.fastmail.com/help/articles/360058752854/)
  with mail access. Store it only in GitHub Secrets. Revoke it in Fastmail to stop access.

Manual runs are previews only. Choose Actions → Board Facebook drafts → Run workflow
and use a date such as 2027-06-05. Preview logs are public. To preview locally
after installing the calendar requirements, run
`python -m scripts.board_drafts --date 2027-06-05`.
Only the first attempt of a scheduled run can send. If delivery fails,
check the run log and use the preview to recover missed drafts manually.
This schedule is independent of Pages. Check Actions after long periods of
repository inactivity, since GitHub can pause scheduled workflows.

### Waynedale event review

[Review public proposals](https://github.com/luapgnibrof/indianvillagefw.org/issues?q=is%3Aissue+is%3Aopen+%22Event+review%22+in%3Atitle)
or [check workflow runs](https://github.com/luapgnibrof/indianvillagefw.org/actions/workflows/waynedale-events.yml).
The scan runs at 7:37 a.m. Fort Wayne time and on pushes to the scanner or workflow.
Manual runs default to a read-only preview. This is separate from the news posts workflow.
Reviewers can watch repository issues for GitHub notifications.

1. Check the linked source for the date, audience, location, cost and cancellations.
   A headline may describe a story instead of the event. Edit the JSON in the issue
   body to make the title suitable for residents. Fill in missing values. Use
   YYYY-MM-DD and HH:MM (24-hour Fort Wayne time) for one-day events only.
   GitHub issues and comments are public. Keep the hidden marker intact.
2. Compare the proposal with the [community calendar](https://indianvillagefw.org/events/).
   Close an unwanted issue to dismiss it. Closing or labeling never creates an event.
3. An authorized reviewer comments exactly `/approve` on an open proposal from
   github-actions[bot]. Only the JSON and source link will be used. Check for a
   confirmation comment and automatic closure. Check the calendar before retrying
   an interrupted write. To retry, submit a new approval comment.
4. After approval, manage changes or cancellations in Fastmail. The scanner never
   edits or deletes calendar entries. The next website build and existing Facebook
   draft reminders will include approved events like any other public event.

The initial approver is @luapgnibrof. Give other trusted board reviewers appropriate
issue access and add their GitHub logins to the repository Actions variable
`BOARD_APPROVERS` (comma-separated, no spaces or @ signs). Only list people who
can authorize publication. Users without issue editing rights can ask a maintainer
to fill in details before approving.

For writes, set repository Actions secrets `FASTMAIL_USERNAME` (full Fastmail login)
and `FASTMAIL_CALDAV_PASSWORD` (a dedicated app password with calendar access).
Use a login with edit access to exactly one calendar named **IVCA Community Events**.
Prefer a dedicated account shared only into that calendar. App passwords can access
other calendars available to that account. Never paste passwords into issues.
The scanner does not use these credentials. No mail password is needed for review.

Discovery is heuristic. It checks full-text RSS for neighborhood references and
selected Fort Wayne services. It skips past dates, same-day events, and undated
listings. Dates without a year are relative to publication, with a winter rollover.
Review years and times, especially multi-date announcements. The scanner proposes
at most ten new items per run. Open and closed issues suppress repeat suggestions
by source, date, headline and time. A changed article can produce a fresh proposal.
Calendar checks look for same-day title matches or matching times with the same
venue or source. These checks cannot identify every duplicate.

For local testing from the repository root in a Python virtual environment:

```sh
python -m pip install -r scripts/waynedale/requirements.txt
python -m unittest discover -s scripts/waynedale
python -m scripts.waynedale.discover
```

## Membership registration

The [membership page](https://indianvillagefw.org/membership/) prepares a plain-text
message to the board. The resident reviews it and sends it from their own account.
The Mailchimp newsletter remains separate. Dues and member standing stay with the
board. The public site never receives a registration or Fastmail credentials.

The **IVCA membership contacts** workflow runs at minute 13 every hour on GitHub
Actions. It uses the existing `FASTMAIL_USERNAME` and `FASTMAIL_APP_PASSWORD`
for IMAP. Add a separate **Contacts (CardDAV)** app password with write access as
the repository Actions secret `FASTMAIL_CARDDAV_PASSWORD`. Use the personal
address book with private groups named **Owners** and **Renters**. A push or
a manual run with processing off checks the setup without changing live data.
The CardDAV login uses Fastmail's `+Default` suffix for this address book only.
Keep `FASTMAIL_USERNAME` as the full, unmodified Fastmail email address.
A missing or rejected password fails the job and leaves registrations pending.

Keep these app passwords separate. Use `FASTMAIL_CARDDAV_PASSWORD` for
**Contacts** and `FASTMAIL_CALDAV_PASSWORD` for **Calendars**. Run the
membership workflow with processing off after changing the Contacts password
to verify the personal address book and both groups.

- Keep registrations in Inbox or **Residents & Membership** until processed.
  The workflow reads messages with subject `IVCA membership registration`.
  Fastmail must report a passing DMARC check for the From domain, the form
  email must match that sender, and the address must be in the map index.
- A blank choice leaves contacts and groups unchanged. Owner and Renter are
  self-reported. They update only the two registration groups, never **Rentals**,
  **Former Owners**, or the parcel-based section and street lists.
- For a unique matching email, the name and any recorded street address must agree.
  A new name and email create a private card. Existing personal fields are preserved.
  Multiple matches, a same-name contact with a different email, unknown addresses
  and verification failures are held for manual review.
- Review flagged registration messages in Fastmail. Processed and held messages
  have IMAP keywords `IVCARegDone` and `IVCARegReview` respectively. The workflow
  preserves read status and folder placement. After a correction, ask the
  resident to send a fresh registration or update the private groups manually.
- For offline tests, install `defusedxml==0.7.1` and run
  `python -m unittest scripts.test_registration` at the repository root.
  Use synthetic data only in tests, logs, issues and commits.

### Private postal follow-up

The initial postal review is closed. The remaining ambiguous address needs
delivery details before any further corrections. Recurring retries have stopped.
Changes to postal code run tests and a read-only check of the closed archive.
Only a manual dispatch with an enabled, unfinished private selection can run
lookups. The selection is limited to the original outstanding entries. It requires the existing Fastmail Files and CardDAV
credentials. The address book is processed in memory. Only address fields
are passed through temporary memory to a separate USPS browser step without
Fastmail credentials. Never upload contacts, query files, results or browser
traces to this repository or its artifacts.

The public library check must succeed before any automated lookups. A unique exact
USPS match and unchanged original identity and address are required.
The workflow verifies a private backup before any edit, uses conditional
writes and verifies a second export against the expected contents. A pending
transaction blocks new edits until privately reconciled. Review status and
the HTML report in private Fastmail Files. Once complete or disabled in the
private configuration, runs skip the address book and lookup. Run the offline
tests with `python -m unittest scripts.test_zip_review` using the membership
test dependencies above.
