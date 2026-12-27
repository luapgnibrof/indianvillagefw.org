# How to Add & Edit Posts on the Indian Village Website

This guide is for IVCA Board members who need to publish content to [indianvillagefw.org](https://indianvillagefw.org). No coding experience is required.

---

## How the Site Works (30-second version)

The website is a collection of simple text files stored on GitHub. When you add or edit a file and save it, the site automatically rebuilds and publishes itself -- usually within about 1 minute. That's it.

Posts are written in **Markdown**, a lightweight way to format text. If you've ever used Reddit, Slack, or Discord formatting, you've already used Markdown.

---

## Option A: Edit Directly on GitHub (Easiest -- No Software Needed)

This is the simplest method. All you need is a web browser and a GitHub account.

### First-Time Setup

1. Create a free GitHub account at https://github.com/signup
2. Ask Paul to add you as a collaborator on the repository

### Adding a New Post

1. Go to https://github.com/luapgnibrof/indianvillagefw.org
2. Navigate to the **content/posts/** folder
3. Click the **"Add file"** button (top right), then **"Create new file"**
4. Name your file using this pattern:

   ```
   YYYY-MM-DD-short-description.md
   ```

   Examples:
   - `2026-04-01-financial-report-march-2026.md`
   - `2026-04-15-board-meeting-minutes-april-2026.md`
   - `2026-05-01-neighborhood-cleanup-day.md`

5. Paste the following template into the file and fill in your content:

   ```
   ---
   title: "Your Post Title Here"
   date: 2026-04-01T00:00:00-04:00
   author: "Your Name"
   categories: ["Financial"]
   ---

   Write your post content here.
   ```

6. Click **"Commit changes..."** (green button)
7. In the popup, leave "Commit directly to the main branch" selected
8. Click **"Commit changes"**

The site will rebuild and your post will be live within about 1 minute.

### Editing an Existing Post

1. Go to https://github.com/luapgnibrof/indianvillagefw.org
2. Navigate to **content/posts/** and click the file you want to edit
3. Click the **pencil icon** (top right of the file content) to edit
4. Make your changes
5. Click **"Commit changes..."** and confirm

---

## Option B: Edit on Your Computer (For Frequent Contributors)

If you'll be posting regularly, working locally lets you preview changes before publishing.

### One-Time Setup

1. Install [Git](https://git-scm.com/downloads)
2. Install [Hugo Extended](https://gohugo.io/installation/) (v0.159 or newer)
3. Clone the repository:

   ```
   git clone https://github.com/luapgnibrof/indianvillagefw.org.git
   cd indianvillagefw.org
   ```

### Adding a New Post

1. Create a new file in the `content/posts/` folder. You can copy an existing post as a starting point, or run:

   ```
   hugo new posts/2026-04-01-financial-report-march-2026.md
   ```

2. Open the file in any text editor (Notepad, VS Code, etc.) and write your content

3. Preview locally:

   ```
   hugo server --buildFuture
   ```

   Open http://localhost:1313 in your browser. Changes auto-reload as you save.

4. When you're happy with it, publish:

   ```
   git add .
   git commit -m "Add March 2026 financial report"
   git push
   ```

The site will be live within about 1 minute.

---

## Post Template Reference

Every post starts with a **front matter** block between the `---` lines. This tells the site how to display the post.

```
---
title: "Financial Report - March 2026"
date: 2026-04-01T00:00:00-04:00
author: "Monica Hadsall"
categories: ["Financial"]
---
```

| Field | What to put |
|-------|-------------|
| `title` | The post title, in quotes |
| `date` | Publication date in `YYYY-MM-DDT00:00:00-04:00` format (Eastern time) |
| `author` | Your name, in quotes |
| `categories` | One of: `["Newsletter"]`, `["Financial"]`, `["HOA"]`, `["Event"]`, or `["Local News"]` |

### Categories

| Category | Use for |
|----------|---------|
| `Newsletter` | Monthly newsletters (link to Mailchimp archive) |
| `Financial` | Monthly financial reports |
| `HOA` | Board meeting minutes, bylaws, association announcements |
| `Event` | Garage sales, community events, parades, concerts |
| `Local News` | News stories about Indian Village from local media |

---

## Adding a community event

Use **IVCA Community Events** in Fastmail for public events. Add the date,
start and end time, location and description. Use Repeat for a series. Review
the [calendar instructions](README.md#ivca-community-events) before publishing.
The website checks for changes hourly. For a separate announcement, write a
news post without the Event category to avoid a duplicate calendar listing.
Existing Event posts remain visible through their local event day.

## Updating Local Projects

The **Local Projects** page is managed through a data file at `data/projects.yaml`. The automated system updates it weekly for projects on the city's Engage Fort Wayne platform, but you can also update it manually at any time.

### What each field does

| Field | What to change |
|-------|----------------|
| `status` | `active` = green badge, `planned` = blue badge, `completed` = grey badge |
| `status_label` | The text inside the badge. Change to reflect current phase, e.g. `"In Progress"`, `"Complete"` |
| `latest_update` | Short one-liner shown on the homepage feed. Keep it to one or two sentences. |
| `updated` | Today's date in `YYYY-MM-DD` format |
| `neighborhood_impact` | Longer description shown on the projects detail page |

### How to edit on GitHub

1. Go to https://github.com/luapgnibrof/indianvillagefw.org
2. Click on the **data/** folder, then **projects.yaml**
3. Click the pencil icon to edit
4. Find the project you want to update and change the relevant fields
5. Commit the changes — the site will update within ~1 minute

### Example: marking a project complete

```yaml
status: "completed"
status_label: "Complete"
updated: "2026-06-05"
latest_update: "June 2026 — Construction is complete. All lanes are open."
```

---

## Automated Pull Requests

The site runs two automations that may send you a pull request notification on GitHub:

### Daily — Local News

Every morning the system searches Waynedale News and Google News for Indian Village mentions, including those in article text and route lists when available and creates draft posts for any new ones it finds. If it finds something, GitHub will open a pull request called **"New local news articles found"**.

**What to do:**
- Go to https://github.com/luapgnibrof/indianvillagefw.org/pulls
- Read each original story. Check the summary and body for local relevance, dates, amounts, eligibility and working links. AI drafts can make factual errors. Remove unrelated posts.
- For an incomplete draft, write a short `summary` in the front matter explaining what matters to Indian Village. Repeat it in the body, add a useful detail or next step, keep the source link and remove `draft: true`.
- If the articles look relevant, click **"Merge pull request"** to publish them
- If they're not relevant, click **"Close pull request"** to discard

### Wednesday — Project Updates

Every Wednesday morning the system checks the City's Engage Fort Wayne pages for construction updates. If it finds new text, it opens a pull request called **"Local project updates found"**.

**What to do:**
- Review the updated text in the PR — the script extracts text from the project pages, so it may occasionally pull in imprecise or garbled text
- If the update looks accurate, merge it
- If the text needs cleaning up, edit `data/projects.yaml` directly (or edit the file in the PR branch) before merging

---

## Markdown Quick Reference

Here's how to format your post content:

| What you want | What you type | What it looks like |
|--------------|---------------|--------------------|
| Bold text | `**bold text**` | **bold text** |
| Italic text | `*italic text*` | *italic text* |
| Link | `[link text](https://example.com)` | [link text](https://example.com) |
| Heading | `## Section Title` | (large bold heading) |
| Smaller heading | `### Subsection` | (medium bold heading) |
| Bulleted list | `- Item one` | - Item one |
| Numbered list | `1. First item` | 1. First item |
| Horizontal line | `---` | (divider line) |
| Blockquote | `> quoted text` | > quoted text |
| Table row | `\| Col 1 \| Col 2 \|` | (table) |

### Example: Financial Report Post

```
---
title: "Financial Report - March 2026"
date: 2026-04-01T00:00:00-04:00
author: "Monica Hadsall"
categories: ["Financial"]
---

This report contains the full and complete financial information we have
available, collected from bank account balances, all sources of income,
and all expenses for the previous month.

Beginning balance from February: **$943.07**

**Income:**
- Dues received: $40.00

**Expenses:**
- AEP entrance monument lights: -$19.50

**Ending total: $963.57**
```

### Example: Meeting Minutes Post

```
---
title: "Board Meeting Minutes - April 3, 2026"
date: 2026-04-04T00:00:00-04:00
author: "Ken Hull"
categories: ["HOA"]
---

**INDIAN VILLAGE COMMUNITY ASSOCIATION**
**BOARD OF GOVERNORS - REGULAR MEETING MINUTES**

**Date:** April 3, 2026
**Format:** Virtual (Video Conference)
**Presiding:** Paul Forbing, President

## 1. Call to Order

Meeting called to order at 7:00 PM.

## 2. Old Business

Discussion about the entrance wall restoration project...

## 3. Adjournment

Meeting adjourned at 8:15 PM.
```

---

## Troubleshooting

**My post isn't showing up on the site.**
- Make sure the file is in the `content/posts/` folder (not somewhere else)
- Check that the filename ends in `.md`
- Wait 1-2 minutes for the build to complete — check [build status](https://github.com/luapgnibrof/indianvillagefw.org/actions)
- Note: future-dated posts *do* appear on the site (the build includes them), so a future date is fine for upcoming events

**The homepage callout is showing the wrong event.**
- Check the end time in Fastmail, the last successful deployment, and dates of legacy Event posts.

**I made a mistake in a post.**
- Just edit the file again and save/commit. The site will rebuild automatically.

**I want to remove a post.**
- Delete the file from `content/posts/` on GitHub or locally, then commit and push.

**The automated project update PR has garbled text.**
- Close the PR without merging. Edit `data/projects.yaml` directly with accurate information instead.

**A workflow is failing / the site didn't deploy.**
- Check https://github.com/luapgnibrof/indianvillagefw.org/actions for error details
- If the deploy fails with "not permitted to create pull requests": go to Settings → Actions → General → enable *Read and write permissions* and *Allow GitHub Actions to create and approve pull requests*

**I need help.**
- Contact Paul at board@indianvillagefw.org

---

## Quick Links

- **Website**: https://indianvillagefw.org
- **GitHub repo**: https://github.com/luapgnibrof/indianvillagefw.org
- **Posts folder** (add/edit here): https://github.com/luapgnibrof/indianvillagefw.org/tree/main/content/posts
- **Projects data**: https://github.com/luapgnibrof/indianvillagefw.org/blob/main/data/projects.yaml
- **Open pull requests**: https://github.com/luapgnibrof/indianvillagefw.org/pulls
- **Build status**: https://github.com/luapgnibrof/indianvillagefw.org/actions

---

## Quick-Start: Post a Financial Report

Click the link below to open a new file on GitHub with the financial report template pre-filled. You'll just need to update the title, date, and numbers.

**[Click here to start a new financial report](https://github.com/luapgnibrof/indianvillagefw.org/new/main?filename=content/posts/YYYY-MM-DD-financial-report-MONTH-YEAR.md&value=---%0Atitle%3A%20%22Financial%20Report%20-%20%22%0Adate%3A%202026-01-01T00%3A00%3A00-04%3A00%0Aauthor%3A%20%22Monica%20Hadsall%22%0Acategories%3A%20%5B%22Financial%22%5D%0Atags%3A%20%5B%22financial%20report%22%2C%20%22treasurer%22%5D%0A---%0A%0AThis%20report%20contains%20the%20full%20and%20complete%20financial%20information%20we%20have%20available%2C%20collected%20from%20bank%20account%20balances%2C%20all%20sources%20of%20income%2C%20and%20all%20expenses%20for%20the%20previous%20month.%0A%0ABeginning%20balance%20from%20%3A%20%2A%2A%24%2A%2A%0A%0A%2A%2AIncome%3A%2A%2A%0A-%20Dues%20received%3A%20%24%0A%0A%2A%2AExpenses%3A%2A%2A%0A-%20AEP%20entrance%20monument%20lights%3A%20-%24%0A%0A%2A%2AEnding%20total%3A%20%24%2A%2A%0A)**

Once the page opens:

1. **Rename the file** — replace `YYYY-MM-DD-financial-report-MONTH-YEAR.md` with the actual date, e.g. `2026-04-01-financial-report-march-2026.md`
2. **Update the title** — e.g. `Financial Report - March 2026`
3. **Update the date** — e.g. `2026-04-01T00:00:00-04:00`
4. **Fill in the numbers**
5. Click **"Commit changes..."** → **"Commit directly to the main branch"** → **"Commit changes"**

The site will be live within about 1 minute.

## Updating the neighborhood railroad crossings

The [crossings page](https://indianvillagefw.org/crossings/) accepts reports by email.
Residents must send the draft to the board themselves. Check the observation time,
location and source before sharing anything. The board inbox is for routine updates.
Direct emergencies to 911.

### Recent observations

1. Look for **IVCA crossing report** in the board inbox. Confirm which set of tracks
   the person saw. A train on one line does not establish conditions at the next crossing.
2. Copy just the single line under **For IVCA review**. It contains the observation
   time in UTC, DOT number and one of `stopped`, `moving`, `work` or `reopened`.
   If that line is missing, ask which tracks and when. Use the private crossing log
   for older or approximate reports.
3. As a site editor, [edit the public updates file](https://github.com/luapgnibrof/indianvillagefw.org/edit/main/static/crossing-updates.txt).
   Keep the two comment lines. Replace any earlier line for that DOT number or
   add the new line at the bottom. Never paste names, contact information, the
   whole email or a signature. Git history is public.
4. Commit the change to main and check the page after deployment. Delete an
   incorrect report if necessary. A new observation of traffic moving supersedes a
   blockage. The page checks for updates every minute and stops showing a report
   30 minutes after the observation. Publishing and caching can add a delay.

### Planned work

Confirm the affected crossing, dates and any detour with the city or railroad.
Create an event in Fastmail on **IVCA Community Events**. Start the title with
`Rail crossing ` followed by the road, side and restriction. For example,
**Rail crossing — Nuttman Avenue west closed for repairs**. Set the start and
end in Fort Wayne time, enter the DOT number in Location and put the public
notice source and detour in the description. This calendar is public.

The next site build picks up the event on both the crossings and events pages.
The scheduled build runs hourly. Update or cancel the original calendar event
if plans change. Record the notice date and actual closure in the private log.
