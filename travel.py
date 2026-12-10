"""Travel workspace, literal place suggestions and confirmed map references."""
import hashlib
import json
import math
import re
from typing import Literal
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import ProxyHandler, Request as URLRequest, build_opener

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from intelligence import NoRedirect

Category = Literal["attractions", "restaurants", "hotels", "activities", "transport"]
CATEGORIES = {
    "attractions": "museum|gallery|temple|castle|palace|park|gardens?|zoo|cathedral|shrine|monument|lighthouse|beach|tower|aquarium",
    "restaurants": "restaurant|café|cafe|bistro|bakery|diner|pizzeria",
    "hotels": "hotel|hostel|resort|inn|guesthouse",
    "activities": "trail|tour|workshop|cruise|market",
    "transport": "station|airport|terminal|pier|port",
}
NOUN = "|".join(CATEGORIES.values())
WORD = r"[A-ZÀ-ÖØ-Þ][\w’'.-]*"
PLACE = rf"{WORD}(?:(?:[ \t]+(?:of|the|de|du|la|le|and|&))?[ \t]+{WORD}){{0,5}}"
PREFIX = re.compile(rf"(?i:\b(?:visit|explore|stay at|dine at|eat at|stop at|head to|walk to|take a train from|meet at))\s+({PLACE})")
SUFFIX = re.compile(rf"\b({PLACE}[ \t]+(?i:{NOUN}))\b")
NOISE = {"visit", "explore", "the", "then", "next", "after", "before", "in",
         "try", "see", "stay", "start", "stop", "take", "meet"}
BASE = "/api/books/{book}/travel"


class Place(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: Category
    notes: str = Field(default="", max_length=2000)
    visited: bool = False
    rating: int | None = Field(default=None, ge=1, le=5)
    map_reference: str = Field(default="", max_length=600)
    confirm_pin: bool = False
    suggestion: int | None = None


class Day(BaseModel):
    day: int = Field(ge=1, le=60)
    places: list[int] = Field(max_length=100)


class Plan(BaseModel):
    days: list[Day] = Field(max_length=60)
    revision: str = Field(min_length=64, max_length=64)


def mentions(*sources):
    """Yield literal place names with their surrounding saved-text excerpt."""
    found = {}
    for source in sources:
        for sentence in re.split(r"(?<=[.!?])\s+|[\r\n]+", (source or "")[:16000]):
            for pattern in (PREFIX, SUFFIX):
                for match in pattern.finditer(sentence):
                    words = match[1].strip(".- ").split()
                    while words and words[0].casefold() in NOISE:
                        words.pop(0)
                    name = " ".join(words)
                    if not 3 <= len(name) <= 120:
                        continue
                    category = next((kind for kind, nouns in CATEGORIES.items()
                                     if re.search(rf"\b(?:{nouns})\b", name, re.I)), "attractions")
                    start = max(0, min(match.start(1) - 80, len(sentence) - 360))
                    found.setdefault(name.casefold(), (name, category, sentence[start:start + 360].strip()))
                    if len(found) >= 12:
                        return list(found.values())
    return list(found.values())


def coordinates(lat, lon):
    latitude, longitude = float(lat), float(lon)
    if not math.isfinite(latitude) or not math.isfinite(longitude) or not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("The reference does not contain valid coordinates.")
    return latitude, longitude


def fetch_node(identifier):
    request = URLRequest(
        f"https://api.openstreetmap.org/api/0.6/node/{identifier}.json",
        headers={"User-Agent":"CLEO-Notes/1.0 (+https://github.com/Luvish6/CLEO-Notes)", "Accept":"application/json"},
    )
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=6) as response:
            payload = response.read(65537)
        if len(payload) > 65536:
            raise ValueError("OpenStreetMap response exceeded the size limit.")
        data = json.loads(payload)
        node = next(element for element in data["elements"]
                    if element["type"] == "node" and element["id"] == identifier and element.get("visible", True))
        return coordinates(node["lat"], node["lon"])
    except (OSError, ValueError, TypeError, KeyError, StopIteration):
        raise ValueError("OpenStreetMap could not verify this node. Try again or share a marker link.") from None


def resolve_reference(value, confirm_pin, existing=None):
    value = value.strip()
    if not value:
        return None, None, "", ""
    if existing and value == existing["map_reference"]:
        return tuple(existing[key] for key in ("latitude", "longitude", "map_reference", "coordinate_source"))
    try:
        url = urlsplit(value)
    except ValueError:
        raise ValueError("Enter an OpenStreetMap marker or node link.") from None
    if url.scheme != "https" or url.netloc.lower() not in {"www.openstreetmap.org", "openstreetmap.org"}:
        raise ValueError("Enter an HTTPS OpenStreetMap marker or node link.")
    node = re.fullmatch(r"/node/([1-9][0-9]{0,17})/?", url.path)
    if node:
        lat, lon = fetch_node(int(node[1]))
        return lat, lon, f"https://www.openstreetmap.org/node/{node[1]}", "osm_node"
    query = parse_qs(url.query, keep_blank_values=True)
    if url.path in {"", "/"} and all(len(query.get(key, [])) == 1 for key in ("mlat", "mlon")):
        if not confirm_pin:
            raise ValueError("Confirm that you checked the marker on OpenStreetMap.")
        try:
            lat, lon = coordinates(query["mlat"][0], query["mlon"][0])
        except ValueError:
            raise ValueError("The reference does not contain valid coordinates.") from None
        ref = "https://www.openstreetmap.org/?" + urlencode({"mlat":lat,"mlon":lon}) + f"#map=16/{lat}/{lon}"
        return lat, lon, ref, "confirmed_pin"
    raise ValueError("Use a node link or a share link with a marker. A map viewport by itself does not identify a place.")


def own_book(conn, owner, book):
    if not conn.execute("SELECT 1 FROM books WHERE id=? AND owner=? AND travel_destination<>''", (book,owner)).fetchone():
        raise HTTPException(404, "Travel Book unavailable.")


def owned_place(conn, book, place):
    row = conn.execute("SELECT * FROM travel_places WHERE id=? AND book=?", (place,book)).fetchone()
    if row is None:
        raise HTTPException(404, "Place unavailable.")
    return row


def pending(conn, book, identifier):
    row = conn.execute(
        """SELECT s.id FROM travel_suggestions s JOIN items i ON i.id=s.item AND i.book=s.book
           WHERE s.id=? AND s.book=? AND s.status='pending'""", (identifier,book),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "This suggestion is no longer available.")


def place_values(body, existing):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Enter the place name.")
    try:
        mapped = resolve_reference(body.map_reference, body.confirm_pin, existing)
    except ValueError as issue:
        raise HTTPException(422, str(issue)) from None
    return name, body.category, body.notes.strip(), body.visited, body.rating, *mapped


def stops(conn, book):
    return conn.execute("SELECT day,place FROM travel_stops WHERE book=? ORDER BY day,position", (book,)).fetchall()


def revision(schedule):
    return hashlib.sha256(json.dumps([tuple(row) for row in schedule]).encode()).hexdigest()


def router(db, account):
    routes = APIRouter()

    @routes.get(BASE)
    def view(book: int, request: Request):
        with db() as conn:
            conn.execute("BEGIN")
            own_book(conn, account(conn,request)["id"], book)
            places = conn.execute(
                """SELECT p.id,p.book,p.suggestion,p.name,p.category,p.notes,p.visited,p.rating,
                          p.latitude,p.longitude,p.map_reference,p.coordinate_source,
                          s.excerpt,i.id AS item,i.title AS source_title,COALESCE(i.source_url,i.url) AS source_url
                   FROM travel_places p LEFT JOIN travel_suggestions s ON p.suggestion=s.id
                   LEFT JOIN items i ON s.item=i.id
                   WHERE p.book=? ORDER BY lower(p.name), p.id""", (book,),
            )
            suggestions = conn.execute(
                """SELECT s.id,s.name,s.category,s.excerpt,i.id AS item,i.title AS source_title,
                          COALESCE(i.source_url,i.url) AS source_url
                   FROM travel_suggestions s JOIN items i ON i.id=s.item AND i.book=s.book
                   WHERE s.book=? AND s.status='pending' ORDER BY s.id DESC LIMIT 120""", (book,),
            )
            schedule = stops(conn, book)
            days = {}
            for entry in schedule:
                days.setdefault(entry["day"],[]).append(entry["place"])
            return {"places":list(map(dict,places)), "suggestions":list(map(dict,suggestions)), "revision":revision(schedule),
                    "days":[{"day":day,"places":ids} for day,ids in days.items()]}

    @routes.post(BASE + "/suggestions")
    def scan(book: int, request: Request):
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            own_book(conn, account(conn,request)["id"], book)
            rows = conn.execute(
                """SELECT id,title,content,metadata_description FROM items WHERE book=? AND kind IN ('link','note')
                   ORDER BY id DESC LIMIT 100""", (book,),
            ).fetchall()
            additions = [(book, row["id"], name, name.casefold(), category, excerpt)
                         for row in rows for name,category,excerpt in mentions(row["content"],row["title"],row["metadata_description"])]
            cursor = conn.executemany(
                """INSERT INTO travel_suggestions(book,item,name,name_key,category,excerpt,status) VALUES(?,?,?,?,?,?,'pending')
                   ON CONFLICT(book,item,name_key) DO NOTHING""", additions,
            )
            return {"added":cursor.rowcount}

    @routes.post(BASE + "/suggestions/{identifier}/reject", status_code=204)
    def reject(book: int, identifier: int, request: Request):
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            own_book(conn, account(conn,request)["id"], book)
            pending(conn, book, identifier)
            conn.execute("UPDATE travel_suggestions SET status='rejected' WHERE id=? AND book=?", (identifier,book))

    @routes.post(BASE + "/places", status_code=201)
    def create(book: int, body: Place, request: Request):
        with db() as conn:
            own_book(conn, account(conn,request)["id"], book)
            if body.suggestion is not None:
                pending(conn, book, body.suggestion)
        values = place_values(body, None)
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            own_book(conn, account(conn,request)["id"], book)
            if body.suggestion is not None:
                pending(conn, book, body.suggestion)
                conn.execute("UPDATE travel_suggestions SET status='confirmed' WHERE id=? AND book=?", (body.suggestion,book))
            identifier = conn.execute(
                """INSERT INTO travel_places(book,suggestion,name,category,notes,visited,rating,latitude,longitude,map_reference,coordinate_source)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?) RETURNING id""", (book,body.suggestion,*values),
            ).fetchone()[0]
            return {"id":identifier}

    @routes.put(BASE + "/places/{place}", status_code=204)
    def edit(book: int, place: int, body: Place, request: Request):
        with db() as conn:
            own_book(conn, account(conn,request)["id"], book)
            existing = owned_place(conn,book,place)
        values = place_values(body, existing)
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            own_book(conn, account(conn,request)["id"], book)
            latest = owned_place(conn,book,place)
            if latest["map_reference"] != existing["map_reference"]:
                raise HTTPException(409,"The map reference changed. Reopen this place and try again.")
            conn.execute(
                """UPDATE travel_places SET name=?,category=?,notes=?,visited=?,rating=?,latitude=?,longitude=?,map_reference=?,coordinate_source=?
                   WHERE id=? AND book=?""", (*values,place,book),
            )

    @routes.delete(BASE + "/places/{place}", status_code=204)
    def delete(book: int, place: int, request: Request):
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            own_book(conn, account(conn,request)["id"], book)
            if not conn.execute("DELETE FROM travel_places WHERE id=? AND book=?", (place,book)).rowcount:
                raise HTTPException(404, "Place unavailable.")

    @routes.put(BASE + "/itinerary", status_code=204)
    def itinerary(book: int, body: Plan, request: Request):
        days = [entry.day for entry in body.days]
        if len(set(days)) != len(days) or any(len(set(entry.places)) != len(entry.places) for entry in body.days):
            raise HTTPException(422, "Each day and each stop on a day must be unique.")
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            own_book(conn, account(conn,request)["id"], book)
            if body.revision != revision(stops(conn, book)):
                raise HTTPException(409, "The itinerary changed. Refresh before editing again.")
            valid = {row["id"] for row in conn.execute("SELECT id FROM travel_places WHERE book=?", (book,))}
            if any(place not in valid for entry in body.days for place in entry.places):
                raise HTTPException(422, "Each itinerary stop must belong to this book.")
            conn.execute("DELETE FROM travel_stops WHERE book=?", (book,))
            conn.executemany(
                "INSERT INTO travel_stops(book,day,place,position) VALUES(?,?,?,?)",
                [(book,entry.day,place,index) for entry in body.days for index,place in enumerate(entry.places)],
            )

    return routes
