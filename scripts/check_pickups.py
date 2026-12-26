"""Validate a city calendar transcription and extend the IVCA pickup schedule."""
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

SCHEDULE = Path("data/pickups.json")
SOURCES = Path("pickup-calendars")
LOCAL = ZoneInfo("America/Indiana/Indianapolis")
# These are the public county address points and the polygon layer used by
# garbagerecyclelookup.cityoffortwayne.org. Query only the neighborhood extent.
ADDRESSES = "https://gis1.acimap.us/imapweb/rest/services/QueryLayers/QueryLayers/MapServer/0"
ZONES = ("https://gis.acimap.us/CFWServices/rest/services/CFW_PW_Solid_Waste/"
         "Solid_Waste_Trash_Recycle_Boundaries_PW_Solid_Waste/FeatureServer/0")


def features(layer, fields):
    url = (f"{layer}/query?geometry=-85.1796,41.0455,-85.1642,41.0532"
           f"&geometryType=esriGeometryEnvelope&inSR=4326&outFields={fields}&outSR=4326&f=geojson")
    with urlopen(url, timeout=30) as response:
        data = json.load(response)
    if not data.get("features") or data.get("properties", {}).get("exceededTransferLimit"):
        raise ValueError("City or county returned an incomplete map")
    return data["features"]


def in_ring(point, ring):
    x, y = point
    inside = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
    return inside


def contains(point, geometry):
    polygons = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        polygons = [polygons]
    elif geometry["type"] != "MultiPolygon":
        raise ValueError("Unexpected collection zone geometry")
    return any(in_ring(point, outer) and not any(in_ring(point, h) for h in holes)
               for outer, *holes in polygons)


def check_routes(streets, addresses, zones):
    wanted = {(street.upper(), n) for street, sections in streets.items()
              for numbers in sections.values() for n in numbers}
    seen = set()
    for feature in addresses:
        attrs = feature["properties"]
        key = (attrs["STREET"].upper(), int(attrs["HOUSE_NUMBER"] or 0))
        if key not in wanted:
            continue
        point = feature["geometry"]["coordinates"]
        routes = {(z["properties"]["trash_day"], z["properties"]["recycle_week"])
                  for z in zones if contains(point, z["geometry"])}
        if routes != {("FRIDAY", "A")}:
            raise ValueError("Collection day or recycling zone changed or could not be verified")
        seen.add(key)
    if not wanted or seen != wanted:
        raise ValueError(f"Only {len(seen)} of {len(wanted)} mapped addresses verified")
    return len(seen)


def last_friday(year):
    end = date(year, 12, 31)
    return end - timedelta(days=(end.weekday() - 4) % 7)


def extend(schedule, source, today):
    """Only append a full, consecutive year. Replaying the current year is a check."""
    year = source["year"]
    through = date.fromisoformat(schedule["through"])
    if through != last_friday(through.year) or year not in (through.year, through.year + 1):
        raise ValueError("Calendar must follow the last full year without a gap")
    if year > today.year + 1:
        raise ValueError("Unexpected future year")
    link = source["city_calendar"]
    if not re.fullmatch(r"https://www\.cityoffortwayne\.in\.gov/DocumentCenter/View/[0-9]+", link):
        raise ValueError("Expected an official Fort Wayne calendar document")
    anchor = date.fromisoformat(schedule["first_recycling_friday"])
    friday = last_friday(year - 1) + timedelta(weeks=1)
    expected = []
    while friday.year == year:
        if (friday - anchor).days % 14 == 0:
            expected.append(friday.strftime("%m-%d"))
        friday += timedelta(weeks=1)
    if source["week_a_fridays"] != expected:
        raise ValueError("City Week A dates do not match the neighborhood's recycling cycle")

    if source["marked_holidays"] != sorted(source["service_holidays"]):
        raise ValueError("The marked dates and holiday list disagree")
    shifts = {}
    for key, name in sorted(source["service_holidays"].items()):
        holiday = date.fromisoformat(f"{year}-{key}")
        if holiday.weekday() > 4 or not re.fullmatch(r"[A-Za-z][A-Za-z ’'.-]{1,49}", name):
            raise ValueError("Unrecognized service holiday")
        regular = holiday + timedelta(days=4 - holiday.weekday())
        if regular.year != year or regular.isoformat() in shifts:
            raise ValueError("Ambiguous holiday week")
        shifts[regular.isoformat()] = name
    if not shifts:
        raise ValueError("Empty service holiday list")

    existing = schedule["holiday_delays"]
    if year == through.year:
        old = {d: name for d, name in existing.items() if d.startswith(f"{year}-")}
        if old != shifts or link != schedule["city_calendar"]:
            raise ValueError("Published calendar differs from the city source. Review before replacing dates.")
        return schedule
    if link == schedule["city_calendar"]:
        raise ValueError("The new year repeats the previous document")
    return {**schedule, "revised": today.isoformat(), "through": last_friday(year).isoformat(),
            "city_calendar": link, "holiday_delays": {**existing, **shifts}}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    current = load(SCHEDULE)
    today = datetime.now(LOCAL).date()
    year = date.fromisoformat(current["through"]).year
    candidate = current
    if not (SOURCES / f"{year}.json").is_file():
        raise ValueError("Missing the source for the last published calendar")
    for path in sorted(SOURCES.glob("*.json")):
        if int(path.stem) < year:
            continue
        source = load(path)
        if path.stem != str(source["year"]):
            raise ValueError("Calendar filename does not match the city year")
        candidate = extend(candidate, source, today)
    count = check_routes(load(Path("data/section_addresses.json")),
                         features(ADDRESSES, "STREET,HOUSE_NUMBER"),
                         features(ZONES, "trash_day,recycle_week"))
    print(f"Verified {count} Friday / Week A addresses and schedule through {candidate['through']}")
    if candidate != current:
        SCHEDULE.write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elif today.year > year or (today.year == year and today >= date(year, 12, 28)):
        raise ValueError(f"Still waiting for the {year + 1} city calendar")


if __name__ == "__main__":
    main()
