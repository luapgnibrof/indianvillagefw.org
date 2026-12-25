# Waynedale board email

The daily news and event scanners still propose work in bot PRs and issues.
Waynedale board email checks main at minute 43 each hour. GitHub may delay runs.
Use Actions → Waynedale board email → Run workflow on main for a read-only
preview. Enable Process only to process the live inbox and send due mail.
Push runs preview only. Never run privileged jobs on proposal branches.

Set repository secrets FASTMAIL_USERNAME, FASTMAIL_APP_PASSWORD (Mail with
IMAP and SMTP), and FASTMAIL_CALDAV_PASSWORD (Calendars with write access).
The mail password is also used for the existing board Facebook draft digest.
Keep board replies in the login account's INBOX through processing, including
if the login is subscribed to the board list. Do not auto-file those replies.
Fastmail sends each review to board@indianvillagefw.org. Reply directly with
APPROVE or REJECT and the matching code on the first plain text line. Any
holder can decide within seven days. The first valid reply wins. Do not
forward the code. The private Facebook post review stays on the device.

The workflow handles only complete, supported Waynedale posts and single-day
timed events. Check Actions warnings for incomplete proposals. Correct the
issue JSON or the individual PR file to start a new review. Keep the generated
front matter format, summary as the lead, and original story link. A change
invalidates the old approval. Do not merge batches or comment /approve unless
intentionally using the separate manual publication route.

Each approved article is created separately on main. The scanner remembers PR
markers even after closure. Mixed batches remain open for manual work.
Approved events use the same create-only CalDAV path as manual approvals.
The hourly Pages build picks up changes. A later mail run checks the public
article or both the Fastmail feed and website event before confirming.
Check scheduled Actions regularly, including after long periods of inactivity.

The waynedale-mail-state branch stores public proposal metadata, a random
reference, timestamps, status and a one-way code verifier. Never merge, delete
or reset that branch. Never put mail, sender identities, passwords or codes
in GitHub. A sending or confirming state means the send outcome is uncertain.
Check delivery privately before repairing that branch. If delivery is verified,
change sending to pending or confirming to confirmed. If definitely unsent,
remove only that sending record or return confirming to submitted. A pending
record expires after seven days. For an expired item review the facts again
and revise the proposal before retrying. If a workflow fails after publishing,
check main and Fastmail first. Do not manually duplicate a published item.
