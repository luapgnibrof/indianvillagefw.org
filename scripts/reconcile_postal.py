"""Single commissioning run using the private, independently reviewed USPS form results."""
import os
import re
import sys
from datetime import datetime, timezone

from .zip_review import (CONFIG, STATE, PersonalBook, apply, comparable, export, patched,
                         read, report, select, state_write, target_list)
from .zip_usps import URL


def checked_plan(batch, eligible, now):
    if (batch["version"] != 1 or batch["source"] != URL or
            batch["date"] != now.date().isoformat()):
        raise ValueError()
    plan = []
    unique = set()
    for row in batch["verified"]:
        target = row["target"]
        card, parts, _ = eligible[target]
        postal = row["postal"]
        if (target in unique or row["address"] != parts[2:6]
                or not re.fullmatch(parts[5] + r"-[0-9]{4}", postal)):
            raise ValueError()
        unique.add(target)
        patched(card, target, postal)
        plan.append((card, target, postal))
    if len(eligible) != 6 or len(unique) != 5:
        raise ValueError()
    return plan, {key: eligible[key][1][2:6] for key in eligible.keys() - unique}


def main():
    now = datetime.now(timezone.utc)
    config, version = read(CONFIG)
    state, state_tag = read(STATE)
    if (config.get("enabled") is not True or state.get("pending") or state.get("complete")
            or state["config"] != version or state["retry"] != 6 or state["saved"]):
        raise ValueError()
    targets = target_list(config)
    book = PersonalBook()
    cards = export(book)
    eligible, status = select(cards, targets)
    batch, tag = read("Postal-verified.json")
    plan, hold = checked_plan(batch, eligible, now)
    print("Private selection matched the reviewed results.")
    for card, target, postal in plan:
        live = book.read(card.path)
        if live.etag != card.etag or comparable(live.raw) != comparable(card.raw):
            raise ValueError()
        patched(live, target, postal)
    print("Fresh individual readback passed.")
    if read("Postal-verified.json")[1] != tag:
        raise ValueError()
    stamp = now.strftime("%Y%m%dT%H%M%SZ-") + os.environ["GITHUB_RUN_ID"]
    final, state_tag = apply(book, cards, plan, stamp, version, state_tag)
    print("Private before and after backups verified.")
    remaining, status = select(final, targets)
    if (set(remaining) != hold.keys() or any(status[t] != "Already extended" for _, t, _ in plan)):
        raise ValueError()
    report(targets, status, {}, len(plan), False, now, hold)
    state_write({"config": version, "checked": now.isoformat(), "complete": True,
                 "saved": len(plan), "extended": len(plan), "retry": 0, "manual": len(hold),
                 "source": URL, "mode": "Independently verified in the official form",
                 "backups": stamp}, state_tag)
    print("Verified the final private report and closed the selection.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit("Verification stopped (" + type(error).__name__ + "). Review private status.")
