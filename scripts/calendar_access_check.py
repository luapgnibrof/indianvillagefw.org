"""Check connection and DAV privileges without creating or changing any event."""
import logging
import os
import sys
from urllib.parse import quote, urlsplit

import caldav
from defusedxml import ElementTree as ET
from scripts.waynedale.approve import TARGET, HOST

QUERY = """<d:propfind xmlns:d="DAV:"><d:prop>
<d:displayname/><d:current-user-privilege-set/>
</d:prop></d:propfind>"""


def verify(response):
    if response.status != 207:
        raise ValueError("Unexpected status")
    root = ET.fromstring(response.raw.encode())
    entries = root.findall("{DAV:}response")
    if len(entries) != 1:
        raise ValueError("Unexpected response count")
    props = [stat.find("{DAV:}prop") for stat in entries[0].findall("{DAV:}propstat")
             if " 200 " in stat.findtext("{DAV:}status", "")]
    if not any(p.findtext("{DAV:}displayname") == TARGET for p in props):
        raise ValueError("Mismatched target")
    print("PASS CalDAV authenticated and located the unique IVCA Community Events calendar")
    permissions = {node.tag for p in props
                   for node in p.findall("{DAV:}current-user-privilege-set/{DAV:}privilege/*")}
    if not permissions:
        print("::warning::Calendar server did not return effective privileges")
        return
    if not permissions.intersection({"{DAV:}all", "{DAV:}write", "{DAV:}bind"}):
        raise PermissionError("No permission to add calendar events")
    print("PASS Calendar advertises event creation rights. No event created.")


def main():
    user = os.environ["FASTMAIL_USERNAME"].strip()
    password = os.environ["FASTMAIL_CALDAV_PASSWORD"].strip()
    if not user or not password:
        raise SystemExit("::error::Missing Fastmail calendar credential")
    with caldav.DAVClient(url="https://" + HOST + "/", username=user, password=password,
                          timeout=25, auth_type="basic", enable_rfc6764=False) as client:
        principal = client.principal(url="/dav/principals/user/" + quote(user, safe="@") + "/")
        targets = [c for c in principal.calendars() if c.name == TARGET]
        if len(targets) != 1:
            raise SystemExit("::error::Expected one IVCA Community Events calendar")
        url = str(targets[0].url)
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in (HOST, HOST + ":443") or parts.query or parts.fragment:
            raise ValueError("Unexpected destination")
        verify(client.propfind(url, QUERY, depth=0))


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except Exception as exc:
        print("::error::Calendar access check failed (" + type(exc).__name__ + ")")
        sys.exit(1)
