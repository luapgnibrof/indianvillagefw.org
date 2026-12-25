"""Only the personal Fastmail book. Preserve existing cards and use conditional group writes."""
import base64
import http.client
import os
import re
import uuid
from dataclasses import dataclass
from urllib.parse import quote, unquote, urlsplit

from defusedxml import ElementTree

HOST = "carddav.fastmail.com"
ROLES = {"Owner": "Owners", "Renter": "Renters"}
APPLE = "X-ADDRESSBOOKSERVER-"
REPORT = b"""<c:addressbook-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav">
<d:prop><d:getetag/><c:address-data/></d:prop><c:filter/></c:addressbook-query>"""


class Review(Exception):
    """A board member needs to check this request before any changes."""


def normalized(value):
    return " ".join(value.casefold().split())


def street(value):
    tokens = normalized(value.replace(".", "")).split()
    if tokens:
        tokens[-1] = {"boulevard": "blvd", "lane": "ln", "la": "ln", "drive": "dr",
                      "road": "rd", "trail": "trl", "way": "way", "wy": "way",
                      "court": "ct"}.get(tokens[-1], tokens[-1])
    return " ".join(tokens)


def escape(text):
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise Review()
    return re.sub(r"([\\,;])", r"\\\1", text)


def fold(text):
    # A vCard physical line has a 75-octet limit, including the continuation space.
    lines = [""]
    for char in text:
        if len((lines[-1] + char).encode()) > 75:
            lines.append(" ")
        lines[-1] += char
    return "\r\n".join(lines)


def properties(raw):
    # Unfold for matching. Never reserialize existing people from parsed fields.
    for line in re.split(r"\r?\n(?![ \t])", raw.strip()):
        logical = re.sub(r"\r?\n[ \t]", "", line)
        header, _, value = logical.partition(":")
        key = header.split(";")[0].split(".")[-1].upper()
        yield key, value, line


def member_id(value):
    return re.sub(r"^urn:uuid:", "", value, flags=re.I)


@dataclass
class Card:
    path: str
    etag: str
    raw: str

    def values(self, field):
        return [value for key, value, _ in properties(self.raw) if key == field]

    @property
    def uid(self):
        ids = self.values("UID")
        if len(ids) != 1 or not re.fullmatch(r"[a-zA-Z0-9._@+-]+", member_id(ids[0])):
            raise Review()
        return member_id(ids[0])

    @property
    def name(self):
        value = (self.values("FN") or [""])[0]
        return normalized(re.sub(r"\\([,;\\])", r"\1", value))

    @property
    def kind(self):
        return (self.values(APPLE + "KIND") or self.values("KIND") or ["individual"])[0].lower()

    @property
    def emails(self):
        return {normalized(v) for v in self.values("EMAIL") if v.strip()}

    @property
    def addresses(self):
        fields = [v.split(";") for v in self.values("ADR")]
        return {street(a[2]) for a in fields if len(a) > 2 and a[2].strip()}

    def members(self):
        return {member_id(v) for v in self.values(APPLE + "MEMBER") + self.values("MEMBER")}

    def update_member(self, uid, include):
        if self.kind != "group":
            raise Review()
        if (uid in self.members()) == include:
            return None
        rows = list(properties(self.raw))
        if (rows[0][0:2] != ("BEGIN", "VCARD") or rows[-1][0:2] != ("END", "VCARD")
                or len(self.values("BEGIN")) != 1):
            raise Review()
        result = [line for key, value, line in rows[:-1]
                  if not (key in {APPLE + "MEMBER", "MEMBER"} and member_id(value) == uid)]
        if include:
            prefix = APPLE if self.values(APPLE + "KIND") else ""
            result.append(fold(prefix + "MEMBER:urn:uuid:" + uid))
        return "\r\n".join(result + ["END:VCARD", ""])


def new_contact(request, uid):
    first, _, last = request.name.rpartition(" ")
    fields = ["BEGIN:VCARD", "VERSION:3.0", "UID:" + uid, "FN:" + escape(request.name),
              f"N:{escape(last)};{escape(first)};;;", "EMAIL;TYPE=INTERNET:" + escape(request.email),
              "ADR;TYPE=HOME:;;" + escape(request.address) + ";Fort Wayne;IN;;US",
              "NOTE:Self-reported IVCA registration. Dues tracked separately.", "END:VCARD"]
    return "\r\n".join(fold(field) for field in fields) + "\r\n"


class PersonalBook:
    def __init__(self):
        username = os.environ["FASTMAIL_USERNAME"].strip()
        password = os.environ["FASTMAIL_CARDDAV_PASSWORD"].strip()
        # Fastmail's direct personal address book URL uses +Default on the
        # login only. The URL itself still contains the full account address.
        local, _, domain = username.rpartition("@")
        if not local or not domain:
            raise RuntimeError("Fastmail requires the full email address for CardDAV")
        login = f"{local}+Default@{domain}"
        self.auth = "Basic " + base64.b64encode(f"{login}:{password}".encode()).decode()
        self.path = "/dav/addressbooks/user/" + quote(username, safe="@") + "/Default/"

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPSConnection(HOST, timeout=35)
        try:
            conn.request(method, path, body, {"Authorization": self.auth, **(headers or {})})
            response = conn.getresponse()
            if response.status not in {"REPORT": (207,), "GET": (200,), "PUT": (200, 201, 204)}[method]:
                raise RuntimeError(f"CardDAV {method} HTTP {response.status}")
            return response.read(), response.getheader("ETag")
        finally:
            conn.close()

    def load(self):
        body, _ = self.request("REPORT", self.path, REPORT,
                               {"Depth": "1", "Content-Type": "application/xml; charset=utf-8"})
        cards = []
        for item in ElementTree.fromstring(body).findall("{DAV:}response"):
            href = item.findtext("{DAV:}href", "")
            path = urlsplit(href).path
            data = item.findtext(".//{urn:ietf:params:xml:ns:carddav}address-data")
            base, _, leaf = unquote(path).rpartition("/")
            if base + "/" != unquote(self.path) or leaf in ("", ".", "..") or not data:
                raise RuntimeError("Unexpected CardDAV resource")
            cards.append(Card(path, "", data))
        groups = {}
        for name in ROLES.values():
            match = [c for c in cards if c.kind == "group" and c.name == normalized(name)]
            if len(match) != 1:
                raise RuntimeError("Required private group missing or ambiguous")
            groups[name] = match[0]
        self.groups = groups
        self.people = [c for c in cards if c.kind != "group"]
        if not self.people:
            raise RuntimeError("Incomplete address book")

    def read(self, path):
        content, etag = self.request("GET", path)
        if not etag or etag.startswith("W/"):
            raise RuntimeError("Missing strong CardDAV ETag")
        return Card(path, etag, content.decode("utf-8"))

    def put(self, path, raw, condition):
        self.request("PUT", path, raw.encode("utf-8"),
                     {"Content-Type": "text/vcard; charset=utf-8", **condition})
        return self.read(path)

    def person(self, request):
        found = [c for c in self.people if request.email in c.emails]
        if len(found) > 1:
            raise Review()
        if found:
            card = self.read(found[0].path)
            if (card.kind != "individual" or request.email not in card.emails
                    or card.name != normalized(request.name)
                    or (card.addresses and card.addresses != {street(request.address)})):
                raise Review()
            return card.uid
        # A same-name card without this email may already belong to the resident.
        if any(c.name == normalized(request.name) for c in self.people):
            raise Review()
        uid = str(uuid.uuid4())
        card = self.put(self.path + uid + ".vcf", new_contact(request, uid), {"If-None-Match": "*"})
        if card.uid != uid or card.emails != {request.email}:
            raise RuntimeError("Contact verification failed")
        self.people.append(card)
        return uid

    def set_group(self, group, uid, include):
        old = self.read(self.groups[group].path)
        if old.kind != "group" or old.name != normalized(group):
            raise RuntimeError("Group changed during update")
        raw = old.update_member(uid, include)
        if raw is None:
            return
        updated = self.put(old.path, raw, {"If-Match": old.etag})
        expected = old.members() | {uid} if include else old.members() - {uid}
        if updated.name != old.name or updated.kind != "group" or updated.members() != expected:
            raise RuntimeError("Group verification failed")

    def apply(self, request):
        if not request.role:
            return
        chosen = ROLES[request.role]
        uid = self.person(request)
        self.set_group(chosen, uid, True)
        for other in ROLES.values():
            if other != chosen:
                self.set_group(other, uid, False)
