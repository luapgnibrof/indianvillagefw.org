"""Only address fields reach the official USPS lookup. No credentials in this step."""
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

URL = "https://tools.usps.com/zip-code-lookup.htm?byaddress"
CONTROL = ["900 LIBRARY PLZ", "Fort Wayne", "IN", "46802"]
UNIT = re.compile(r" (APT|APARTMENT|STE|SUITE|UNIT) ([A-Z0-9-]+)$")
SUFFIX = {"PLAZA": "PLZ", "STREET": "ST", "ROAD": "RD", "AVENUE": "AVE", "DRIVE": "DR",
          "BOULEVARD": "BLVD", "COURT": "CT", "LANE": "LN", "TRAIL": "TRL"}


def clean(text):
    return " ".join(text.upper().replace(".", "").split())


def split_unit(text):
    line = clean(text)
    match = UNIT.search(line)
    if match is None:
        return line, ""
    label = {"APARTMENT": "APT", "SUITE": "STE"}.get(match[1], match[1])
    return line[:match.start()], label + " " + match[2]


def street_key(text):
    line, unit = split_unit(text)
    street, space, last = line.rpartition(" ")
    return street + space + SUFFIX.get(last, last), unit


def exact(address, results):
    if len(results) != 1:
        return None
    street, city, state, prefix = address
    lines = [clean(line) for line in results[0] if line.strip()]
    if len(lines) not in (2, 3):
        return None
    place, _, postal = lines[-1].rpartition(" ")
    if (street_key(" ".join(lines[:-1])) != street_key(street)
            or place != clean(city + " " + state)
            or not re.fullmatch(r"[0-9]{5}-[0-9]{4}", postal) or postal[:5] != prefix):
        return None
    return postal


def search(browser, address):
    page = browser.new_page()
    page.set_default_timeout(15000)
    try:
        response = page.goto(URL, wait_until="domcontentloaded", timeout=35000)
        if not response.ok or urlsplit(page.url).netloc != "tools.usps.com" or not page.url.startswith("https:"):
            return []
        street, city, state, prefix = address
        main, unit = split_unit(street)
        page.locator("#tAddress").fill(main)
        if unit:
            page.locator("#tApt").fill(unit)
        page.locator("#tZip-byaddress").fill(prefix)
        rows = page.locator(".zipcode-result-address")
        if rows.count():
            return []
        page.locator("#zip-by-address").click()
        rows.first.wait_for(state="visible")
        page.wait_for_timeout(1000)
        if urlsplit(page.url).netloc != "tools.usps.com" or not page.url.startswith("https:"):
            return []
        return rows.evaluate_all("""els => els.map(el =>
            Array.from(el.querySelectorAll('p'), p => p.textContent))""")
    except Exception:
        return []
    finally:
        page.close()


def run(folder):
    from playwright.sync_api import sync_playwright
    source = folder / "queries.json"
    if not source.exists():
        return
    addresses = json.loads(source.read_bytes())
    source.unlink()
    outcome = {"control": False, "matches": []}
    if addresses:
        with sync_playwright() as driver:
            browser = driver.chromium.launch(channel="chrome")
            try:
                test = search(browser, CONTROL)
                outcome["control"] = exact(CONTROL, test) == "46802-3600"
                if outcome["control"]:
                    print("Public library control passed.")
                    for address in addresses:
                        time.sleep(5)
                        rows = search(browser, address)
                        outcome["matches"].append([address, rows])
                else:
                    print("Public library control incomplete. Deferring lookups.")
            finally:
                browser.close()
    with (folder / "responses.json").open("x") as out:
        json.dump(outcome, out)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        run(Path(os.environ["REVIEW_DIR"]))
    except Exception:
        sys.exit("Postal form access failed. No results accepted.")
