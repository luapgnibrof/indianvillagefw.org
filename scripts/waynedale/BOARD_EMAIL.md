# IVCA board email

The daily news and event scanners still propose work in bot PRs and issues.
IVCA board email checks main at minute 43 each hour. GitHub may delay runs.
Use Actions → IVCA board email → Run workflow on main for a read-only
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
forward the code.

A new valid REJECT reply triggers a separate Fastmail confirmation to the
board with the proposal title and outcome. Event notices include the local
date and time. The message omits the reviewer, reply text and code. Earlier
rejections, withdrawals, expired reviews and manual closures do not trigger
mail. Rejections never publish a post or create a calendar entry.

Only the signed-in Facebook reading and drafting stay on the device.

## Encrypted device inbox

The computer checks the private group and prepares original, public-safe
Board Updates or Newsletter drafts. Keep group content, member information,
source IDs and group links off GitHub and out of mail. The local submit.js
helper runs queue.cjs with the device key. Store the same 32-byte random key
(64 hex digits) in the repository Actions secret IVCA_FACEBOOK_QUEUE_KEY and
the owner's private ~/.local/share/ivca-review/IVCA_FACEBOOK_QUEUE_KEY.txt
file with permissions 0600. Never commit, log or sync that file.

Only the encrypted packets go to board-inbox/ on the ivca-board-inbox branch.
It is public. File counts, timestamps, sizes and opaque IDs are visible.
Each ID is derived locally with HMAC. The original group ID is excluded from
the packet. AES-256-GCM authenticates each packet with its own ID. The check
packet is a fixed synthetic sample and is never eligible for review. Run a
preview after any configuration change. Do not rotate the key without a plan
to move pending packets and retain deduplication. Keep queue.cjs on the
device identical to the reviewed version in scripts/board_inbox/.

The same hourly job checks the packet version before sending and before
publication. A device correction needs a new decision. A withdrawal stops
the pending item. Once handed off, the computer can be off. It must be on
to find a subsequent Facebook edit or deletion. A change cannot recall an
email or undo a completed publication. Approved text goes to a new post on
main. Confirmation follows verification of its live title and summary.
Do not merge or reset the inbox branch. Keep old packets for duplicate
checks. Plan archiving before 1,000 inbox files or 1 MB of ledger entries.

## Waynedale proposals

The Waynedale step handles only complete, supported Waynedale posts and single-day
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

## Recovery

The waynedale-mail-state branch stores public proposal metadata, a random
reference, timestamps, status and a one-way code verifier. Never merge, delete
or reset that branch. Never put mail, sender identities, passwords or codes
in GitHub. A sending or confirming state means the send outcome is uncertain.
For a rejection, status stays rejected and rejection_notice moves from
sending to sent. If it stays at sending, the workflow flags the uncertainty
and will not resend automatically. Verify delivery privately. If definitely
unsent, send the notice manually once. After verifying delivery, set only
rejection_notice to sent, leaving status rejected.

Check delivery privately before repairing that branch. If delivery is verified,
change sending to pending or confirming to confirmed. If definitely unsent,
remove only that sending record or return confirming to submitted. A pending
record expires after seven days. For an expired item review the facts again
and revise the proposal before retrying. If a workflow fails after publishing,
check main and Fastmail first. Do not manually duplicate a published item.
