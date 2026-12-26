"""Keep IVCA working records in a private Fastmail Files directory."""
import base64
import http.client
import os
import ssl
from urllib.parse import quote

ROOT = "/IVCA Private Operations"


def files(method, path, data=b"", headers=None):
    login = os.environ["FASTMAIL_USERNAME"].strip()
    password = os.environ["FASTMAIL_FILES_PASSWORD"].strip()
    if not login or not password:
        raise SystemExit("Fastmail Files connection is not configured")
    auth = base64.b64encode(f"{login}:{password}".encode()).decode()
    conn = http.client.HTTPSConnection("myfiles.fastmail.com", context=ssl.create_default_context(), timeout=30)
    try:
        conn.request(method, quote(path), data, {"Authorization": "Basic " + auth, **(headers or {})})
        response = conn.getresponse()
        return response.status, response.read(8388608)
    finally:
        conn.close()


def directory(path):
    body = b'<propfind xmlns="DAV:"><prop><resourcetype/></prop></propfind>'
    status, _ = files("PROPFIND", path, body, {"Depth": "0", "Content-Type": "application/xml"})
    if status not in (207, 404):
        raise RuntimeError(f"Fastmail Files directory check returned HTTP {status}")
    return status == 207


if __name__ == "__main__":
    if not directory("/"):
        raise SystemExit("Files root unavailable")
    print("Fastmail Files root verified")
    if not directory(ROOT + "/"):
        if files("MKCOL", ROOT)[0] != 201 or not directory(ROOT + "/"):
            raise SystemExit("Could not verify a new top-level working directory")
    print("Working directory is available. No records uploaded.")
