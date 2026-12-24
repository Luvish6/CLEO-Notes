import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Literal
from uuid import UUID
import intelligence as ai
import documents
import study
import source_import
import travel
from runtime import RateLimit, lifespan_for, metadata_worker
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, SecretStr

ROOT = Path(__file__).parent
DATABASE = Path(os.getenv("LINK_NOTES_DB", ROOT / "data/link-notes.sqlite3"))
BACKEND = os.getenv("LINK_NOTES_BACKEND", "sqlite")
if BACKEND not in {"sqlite", "supabase"}:
    raise RuntimeError("LINK_NOTES_BACKEND must be sqlite or supabase.")
SUPABASE = None
if BACKEND == "supabase":
    from supabase_runtime import SupabaseRuntime, utc_stamp
    SUPABASE = SupabaseRuntime()
PUBLIC_ORIGIN = os.getenv("LINK_NOTES_PUBLIC_ORIGIN", "")
if PUBLIC_ORIGIN:
    public_host = urlsplit(PUBLIC_ORIGIN).hostname
    if (not public_host or PUBLIC_ORIGIN != f"https://{public_host}" or not SUPABASE
            or os.getenv("LINK_NOTES_ALLOWED_HOSTS") != public_host
            or os.getenv("LINK_NOTES_SECURE_COOKIE") != "1"
            or any(os.getenv(name) == "1" for name in ("LINK_NOTES_METADATA","LINK_NOTES_HOSTED_AI_APPROVED"))
            or os.getenv("LINK_NOTES_AI_PROVIDER", "") not in {"", "extractive"}
            or os.getenv("LINK_NOTES_OLLAMA_EMBED_MODEL")):
        raise RuntimeError("Production requires a single HTTPS host, Supabase, secure cookies and local extracts.")
COOKIE = "link_notes_session"
CAPTURE_COOKIE = "cleo_capture_scope"
DAY = 86400
COLORS = ("rose", "blue", "mint", "sand")
ITEM_COLUMNS = "id,book,kind,title,url,platform,content,provenance,summary,tags,state,favorite,job,created,review_at,review_step,mime,source_url,thumbnail_mime,metadata_description,ocr_text"
rate = RateLimit()
def background_work():
    if SUPABASE:
        SUPABASE.clean_objects()
    if os.getenv("LINK_NOTES_METADATA") == "1":
        try:
            metadata_worker(db, extractive, storage=SUPABASE)
        except HTTPException:
            logging.getLogger(__name__).warning("Metadata processing will retry on the next worker iteration.")


app = FastAPI(lifespan=lifespan_for(bool(SUPABASE) or os.getenv("LINK_NOTES_METADATA") == "1", background_work))
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
preview = ROOT / "frontend/out"
has_frontend = (preview / "index.html").is_file()
if has_frontend:
    app.mount("/preview", StaticFiles(directory=preview, html=True), name="frontend-preview")


@contextmanager
def db():
    if SUPABASE:
        with SUPABASE.db() as conn:
            yield conn
        return
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    with db() as conn:
        if SUPABASE:
            if not conn.execute("select to_regclass('cleo_runtime.sessions')").fetchone()[0]:
                raise RuntimeError("Apply the Supabase runtime migration before enabling this backend.")
            if PUBLIC_ORIGIN and not conn.execute("select to_regclass('cleo_runtime.request_limits')").fetchone()[0]:
                raise RuntimeError("Apply the production runtime migration before enabling production.")
            return
        conn.execute("BEGIN IMMEDIATE")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        for migration in sorted((ROOT / "migrations").glob("[0-9][0-9][0-9].sql")):
            number = int(migration.stem)
            if number <= version:
                continue
            statement = ""
            for line in migration.read_text(encoding="utf-8").splitlines(keepends=True):
                statement += line
                if sqlite3.complete_statement(statement):
                    conn.execute(statement)
                    statement = ""
            if statement.strip():
                raise RuntimeError(f"Incomplete migration {migration.name}")
            conn.execute(f"PRAGMA user_version = {number}")


initialize()


@app.middleware("http")
async def same_origin(request, call_next):
    path = request.url.path
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if request.headers.get("sec-fetch-site") == "cross-site" or (
            origin and origin != (PUBLIC_ORIGIN or f"{request.url.scheme}://{request.headers.get('host')}")
        ):
            return Response(status_code=403)
        if request.headers.get("transfer-encoding"):
            return Response(status_code=411)
        length = request.headers.get("content-length", "0")
        if not length.isdecimal() or int(length) > 7_100_000:
            return Response(status_code=413)
    expensive = path in {"/api/login", "/api/register", "/api/demo", "/api/ask", "/api/items", "/api/search", "/api/auth/recover", "/api/auth/confirm", "/api/auth/reset"}
    item_request = path.startswith("/api/items/") and path.endswith(("/insights", "/import-source", "/ocr"))
    travel_write = path.startswith("/api/books/") and "/travel/" in path and request.method in {"POST", "PUT"}
    if (request.method == "POST" and (expensive or item_request)) or travel_write:
        client = request.client.host if request.client else "unknown"
        limit = 8 if request.url.path in {"/api/login", "/api/register", "/api/demo", "/api/auth/recover", "/api/auth/confirm", "/api/auth/reset"} else 40
        bucket = path.rsplit("/", 1)[-1] if item_request else path
        if bucket in {"import-source", "ocr"}:
            limit = 6
        if travel_write:
            bucket, limit = "travel-write", 30
        if PUBLIC_ORIGIN:
            try:
                allowed = await run_in_threadpool(SUPABASE.allow_request, digest(client + "|" + bucket), limit)
            except HTTPException:
                return Response('{"detail":"Service temporarily unavailable."}', status_code=503, media_type="application/json")
        else:
            allowed = rate.allow((client, bucket), limit)
        if not allowed:
            return Response('{"detail":"Too many requests. Try again shortly."}', status_code=429, media_type="application/json", headers={"Retry-After":"60"})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    map_page = path in {"/preview", "/preview/", "/preview/index.html"}
    response.headers["Referrer-Policy"] = "strict-origin" if map_page else "no-referrer"
    tiles = " https://tile.openstreetmap.org" if map_page else ""
    response.headers["Content-Security-Policy"] = f"default-src 'self'; img-src 'self' data:{tiles}; style-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


allowed_hosts = [host.strip() for host in os.getenv("LINK_NOTES_ALLOWED_HOSTS", "").split(",") if host.strip()]
if allowed_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts, www_redirect=False)


@app.get("/")
def index():
    if has_frontend:
        return RedirectResponse("/preview/", status_code=307)
    return classic()


@app.get("/classic/")
def classic():
    return FileResponse(ROOT / "static/index.html")


@app.get("/capture/")
def offline_capture():
    return FileResponse(ROOT / "static/offline-capture.html")


@app.get("/capture-worker.js")
def capture_worker():
    return FileResponse(ROOT / "static/capture-worker.js", media_type="application/javascript",
                        headers={"Cache-Control":"no-cache"})


@app.get("/healthz", include_in_schema=False)
def health():
    return {"status":"ok"}


@app.get("/api/capabilities")
def capabilities():
    provider = ai.provider()
    return {"pdf": documents.pdf_available(), "ocr": documents.ocr_engine() is not None,
            "answer_mode": provider[0] if provider else "extractive", **({"email_auth":True} if PUBLIC_ORIGIN else {})}


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=10, max_length=128)
    name: str = Field(default="", max_length=70)


class RecoveryEmail(BaseModel):
    email: str = Field(max_length=254)


class EmailToken(BaseModel):
    token_hash: str = Field(min_length=20, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")


class ResetPassword(EmailToken):
    password: str = Field(min_length=10, max_length=128)


@app.post("/api/auth/recover", status_code=204)
def recover_password(body: RecoveryEmail):
    if not PUBLIC_ORIGIN:
        raise HTTPException(404)
    email = body.email.strip().lower()
    if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        SUPABASE.recover(email)


@app.post("/api/auth/confirm", status_code=204)
def confirm_email(body: EmailToken):
    if not PUBLIC_ORIGIN:
        raise HTTPException(404)
    SUPABASE.consume_email_token(body.token_hash, "email")


@app.post("/api/auth/reset", status_code=204)
def reset_password(body: ResetPassword):
    if not PUBLIC_ORIGIN:
        raise HTTPException(404)
    SUPABASE.consume_email_token(body.token_hash, "recovery", body.password)


class Book(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    color: str = "rose"
    pinned: bool = False
    archived: bool = False
    icon: str | None = None
    travel_destination: str | None = Field(default=None, min_length=1, max_length=160)


class Capture(BaseModel):
    kind: str = "link"
    book: int | None = None
    url: str = Field(default="", max_length=2048)
    title: str = Field(default="", max_length=200)
    content: str = Field(default="", max_length=30000)
    provenance: str = "note"
    attachment: str = Field(default="", max_length=7_000_000)
    capture_id: UUID | None = None
    capture_scope: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


class ItemEdit(BaseModel):
    book: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, max_length=30000)
    summary: str | None = Field(default=None, max_length=10000)
    tags: str | None = Field(default=None, max_length=250)
    provenance: str | None = None
    state: str | None = None
    favorite: bool | None = None


class AuthorizedSource(BaseModel):
    token: SecretStr
    reference: str = Field(default="", max_length=240)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=800)
    book: int | None = None
    inbox_only: bool = False


class StudyResponse(BaseModel):
    question: str = Field(min_length=24, max_length=24)
    mode: str
    answer: str = Field(default="", max_length=100)


class Task(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    due: date | None = None
    done: bool = False
    priority: Literal["low", "normal", "high"] | None = None


class ReviewSettings(BaseModel):
    days: tuple[int, int, int]


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def capture_scope(conn, owner):
    record = conn.execute("SELECT scope FROM capture_scopes WHERE owner=?", (owner,)).fetchone()
    if record:
        return record[0]
    conn.execute("INSERT INTO capture_scopes(owner,scope) VALUES(?,?) ON CONFLICT(owner) DO NOTHING",
                 (owner, secrets.token_hex(16)))
    return conn.execute("SELECT scope FROM capture_scopes WHERE owner=?", (owner,)).fetchone()[0]


def set_capture_cookie(response, scope, max_age):
    response.set_cookie(CAPTURE_COOKIE, scope, max_age=max_age, samesite="strict",
                        secure=os.getenv("LINK_NOTES_SECURE_COOKIE") == "1")


def issue_session(conn, response, owner):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    conn.execute("DELETE FROM sessions WHERE expires<=?", (now,))
    conn.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), owner, now + 14 * DAY))
    set_session_cookies(response, token, capture_scope(conn, owner))


def set_session_cookies(response, token, scope):
    response.set_cookie(COOKIE, token, max_age=14 * DAY, httponly=True, samesite="strict",
                        secure=os.getenv("LINK_NOTES_SECURE_COOKIE") == "1")
    set_capture_cookie(response, scope, 14 * DAY)


def hosted_session(conn, response, owner, tokens):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    conn.execute("DELETE FROM sessions WHERE expires<=?", (now,))
    conn.execute("""INSERT INTO sessions(token,owner,expires,access_token,refresh_token,access_expires)
                    VALUES(?,?,?,?,?,?)""",
                 (digest(token),owner,now+14*DAY,tokens["access_token"],tokens["refresh_token"],tokens["expires_at"]))
    set_session_cookies(response,token,capture_scope(conn,owner))


def account(conn, request):
    token = request.cookies.get(COOKIE, "")
    if SUPABASE:
        if not token:
            raise HTTPException(401, "Sign in to continue.")
        if not hasattr(request.state, "supabase_account"):
            request.state.supabase_account = SUPABASE.session(digest(token))
        owner,email,access = request.state.supabase_account
        conn.scope(owner,write=request.method not in {"GET","HEAD","OPTIONS"})
        row = conn.execute("select runtime_id,name from profiles where owner=?", (owner,)).fetchone()
        if not row:
            raise HTTPException(401, "Sign in to continue.")
        return {"id":owner,"public_id":row["runtime_id"],"email":email,"name":row["name"]}
    user = conn.execute(
        "SELECT u.id,u.email,u.name FROM sessions s JOIN users u ON s.owner=u.id WHERE s.token=? AND s.expires>?",
        (digest(token), time.time()),
    ).fetchone()
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return dict(user)


@app.post("/api/register", status_code=201)
def register(body: Credentials, response: Response):
    email = body.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "Enter a valid email address.")
    if PUBLIC_ORIGIN:
        SUPABASE.signup(email,body.password,body.name.strip())
        return {"verification_required":True}
    if SUPABASE:
        owner = SUPABASE.create_user(email,body.password)
        try:
            tokens = SUPABASE.tokens("password",{"email":email,"password":body.password})
            with db() as conn:
                identifier = conn.execute("insert into profiles(owner,name) values(?,?) returning runtime_id",
                                          (owner,body.name.strip() or email.split("@")[0])).fetchone()[0]
                hosted_session(conn,response,owner,tokens)
        except Exception:
            SUPABASE.delete_user(owner)
            raise
        return {"id":identifier}
    salt = secrets.token_bytes(16)
    try:
        with db() as conn:
            owner = conn.execute("INSERT INTO users(email,name,password) VALUES(?,?,?)",
                                 (email, body.name.strip() or email.split("@")[0], salt.hex() + ":" + password_hash(body.password, salt))).lastrowid
            issue_session(conn, response, owner)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "An account already uses this email.")
    return {"id": owner}


@app.post("/api/login")
def login(body: Credentials, response: Response):
    if SUPABASE:
        tokens = SUPABASE.tokens("password",{"email":body.email.strip().lower(),"password":body.password})
        user = SUPABASE.verified_user(tokens["access_token"])
        owner = str(UUID(user["id"]))
        if PUBLIC_ORIGIN and (not user.get("email_confirmed_at") or user.get("is_anonymous")):
            raise HTTPException(401, "Confirm your email before signing in.")
        with db() as conn:
            if PUBLIC_ORIGIN:
                name = (user.get("user_metadata") or {}).get("name")
                name = name.strip()[:70] if isinstance(name,str) else ""
                conn.execute("insert into profiles(owner,name) values(?,?) on conflict(owner) do nothing",
                             (owner,name or user["email"].split("@")[0]))
            row = conn.execute("select runtime_id from profiles where owner=?", (owner,)).fetchone()
            if not row:
                raise HTTPException(401, "Sign in to continue.")
            hosted_session(conn,response,owner,tokens)
        return {"id":row[0]}
    with db() as conn:
        row = conn.execute("SELECT id,password FROM users WHERE email=?", (body.email.strip().lower(),)).fetchone()
        salt, stored = row["password"].split(":") if row else ("00" * 16, "0" * 128)
        valid = hmac.compare_digest(stored, password_hash(body.password, bytes.fromhex(salt)))
        if not row or not valid:
            raise HTTPException(401, "Email or password is incorrect.")
        issue_session(conn, response, row["id"])
    return {"id": row["id"]}


@app.post("/api/logout", status_code=204)
def logout(request: Request, response: Response):
    with db() as conn:
        conn.execute("DELETE FROM sessions WHERE token=?", (digest(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE)
    response.delete_cookie(CAPTURE_COOKIE)


@app.delete("/api/account", status_code=204)
def delete_account(request: Request, response: Response):
    with db() as conn:
        owner = account(conn, request)["id"]
        if not SUPABASE:
            conn.execute("DELETE FROM users WHERE id=?", (owner,))
    if SUPABASE:
        SUPABASE.delete_user(owner)
        SUPABASE.clean_objects()
    response.delete_cookie(COOKIE)
    response.delete_cookie(CAPTURE_COOKIE)


@app.get("/api/capture-context")
def capture_context(request: Request, response: Response):
    with db() as conn:
        owner = account(conn, request)["id"]
        scope = capture_scope(conn, owner)
        if request.cookies.get(CAPTURE_COOKIE) != scope:
            if SUPABASE:
                with db() as private:
                    expires = private.execute("SELECT expires FROM sessions WHERE token=? AND owner=?",
                                              (digest(request.cookies.get(COOKIE, "")),owner)).fetchone()
            else:
                expires = conn.execute("SELECT expires FROM sessions WHERE token=? AND owner=?",
                                       (digest(request.cookies.get(COOKIE, "")),owner)).fetchone()
            if expires:
                set_capture_cookie(response, scope, max(0, int(expires[0] - time.time())))
        books = conn.execute("SELECT id,title FROM books WHERE owner=? AND NOT archived ORDER BY title,id",(owner,))
        return {"scope":scope,"books":list(map(dict,books))}


def owned(conn, table, owner, identifier):
    row = conn.execute(f"SELECT id FROM {table} WHERE id=? AND owner=?", (identifier, owner)).fetchone()
    if not row:
        raise HTTPException(404, "This item could not be found.")


@app.get("/api/library")
def library(request: Request):
    with db() as conn:
        user = account(conn, request)
        owner = user["id"]
        books = conn.execute("SELECT * FROM books WHERE owner=? ORDER BY pinned DESC,id DESC", (owner,))
        items = conn.execute(f"SELECT {ITEM_COLUMNS} FROM items WHERE owner=? ORDER BY created DESC,id DESC", (owner,))
        tasks = conn.execute("SELECT * FROM tasks WHERE owner=? ORDER BY done,due NULLS FIRST,id DESC", (owner,))
        books,tasks = list(map(dict,books)),list(map(dict,tasks))
        if SUPABASE:
            user["id"] = user.pop("public_id")
            for row in [*books,*tasks]:
                row["owner"] = user["id"]
        return {"user": user, "books": books, "items": list(map(dict, items)),
                "tasks": tasks, "review_days": review_days(conn,owner)}


def review_days(conn, owner):
    if SUPABASE:
        return tuple(conn.execute("SELECT review_days FROM profiles WHERE owner=?", (owner,)).fetchone()[0])
    raw = conn.execute("SELECT review_days FROM users WHERE id=?", (owner,)).fetchone()[0]
    return tuple(map(int, raw.split(",")))


@app.put("/api/settings/review", status_code=204)
def set_review_days(body: ReviewSettings, request: Request):
    first, second, third = body.days
    if not 1 <= first < second < third <= 365:
        raise HTTPException(422, "Choose three increasing day offsets from 1 to 365.")
    with db() as conn:
        owner = account(conn, request)["id"]
        if SUPABASE:
            conn.execute("UPDATE profiles SET review_days=?::smallint[] WHERE owner=?", (list(body.days),owner))
        else:
            conn.execute("UPDATE users SET review_days=? WHERE id=?", (",".join(map(str,body.days)), owner))


def book_values(book):
    if book.color not in COLORS or not book.title.strip():
        raise HTTPException(422, "Choose a color and enter a book title.")
    if book.icon not in {None, "", "pages", "travel", "ideas", "nature", "recipes", "study", "favorites"}:
        raise HTTPException(422, "Choose a supported book icon.")
    destination = book.travel_destination.strip() if book.travel_destination is not None else None
    if destination == "":
        raise HTTPException(422, "Enter a destination for this Travel Book.")
    return book.title.strip(), book.description.strip(), book.color, book.pinned, book.archived, book.icon, destination


@app.post("/api/books", status_code=201)
def create_book(body: Book, request: Request):
    with db() as conn:
        return {"id": conn.execute("""INSERT INTO books(title,description,color,pinned,archived,icon,travel_destination,owner)
                                     VALUES(?,?,?,?,?,COALESCE(?,''),COALESCE(?,''),?) RETURNING id""",
                                  (*book_values(body), account(conn, request)["id"])).fetchone()[0]}


@app.put("/api/books/{identifier}", status_code=204)
def edit_book(identifier: int, body: Book, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        owned(conn, "books", owner, identifier)
        conn.execute("""UPDATE books SET title=?,description=?,color=?,pinned=?,archived=?,
                        icon=COALESCE(?,icon),travel_destination=COALESCE(?,travel_destination) WHERE id=? AND owner=?""",
                     (*book_values(body), identifier, owner))


@app.delete("/api/books/{identifier}", status_code=204)
def delete_book(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        owned(conn, "books", owner, identifier)
        conn.execute("UPDATE items SET book=NULL WHERE book=? AND owner=?", (identifier, owner))
        conn.execute("DELETE FROM books WHERE id=? AND owner=?", (identifier, owner))


app.include_router(travel.router(db, account))


def normalized_url(value):
    try:
        if re.search(r"[\x00-\x20\x7f\\]", value.strip()):
            raise ValueError()
        parts = urlsplit(value.strip())
        host = parts.hostname.encode("idna").decode().lower().rstrip(".")
        if parts.scheme not in {"http", "https"} or not host or parts.username is not None or parts.password is not None:
            raise ValueError()
        port = parts.port
        authority = f"[{host}]" if ":" in host else host
        if port and (parts.scheme, port) not in {("http", 80), ("https", 443)}:
            authority += f":{port}"
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                 if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "igsh", "si"}]
        path = parts.path or "/"
        platform = "Web"
        if host in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}:
            platform = "YouTube"
            video = path.split("/")[1] if host == "youtu.be" else dict(query).get("v")
            if path.startswith("/shorts/"):
                video = path.split("/")[2]
            if video and re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
                return f"https://www.youtube.com/watch?v={video}", platform, "YouTube video"
        for domain, name in (("instagram.com", "Instagram"), ("linkedin.com", "LinkedIn")):
            if host == domain or host.endswith("." + domain):
                platform = name
        return urlunsplit((parts.scheme, authority, path, urlencode(query), "")), platform, host
    except (AttributeError, UnicodeError, ValueError):
        raise HTTPException(422, "Enter a valid HTTP or HTTPS URL.")


def extractive(content):
    if not content.strip():
        return ""
    return " ".join(re.split(r"(?<=[.!?])\s+", content.strip(), maxsplit=3)[:3])[:650]


@app.post("/api/items", status_code=201)
def capture(body: Capture, request: Request):
    url, mime, data, file_hash, source_url = None, None, None, None, None
    client_id = str(body.capture_id) if body.capture_id else None
    if bool(client_id) != bool(body.capture_scope) or (client_id and body.kind not in {"link","note"}):
        raise HTTPException(422, "Offline capture requires an account scope and a note or URL.")
    payload_digest = digest(json.dumps(body.model_dump(mode="json", exclude={"capture_id","capture_scope"}),sort_keys=True)) if client_id else None
    pages = []
    title = body.title.strip()
    content = body.content.strip()
    if body.kind == "link":
        url, platform, hostname = normalized_url(body.url)
        title = title or hostname
        if body.provenance not in {"note", "caption", "transcript"}:
            raise HTTPException(422, "Choose caption or transcript.")
        provenance = (body.provenance if body.provenance != "note" else "caption") if content else "url only"
    elif body.kind == "note" and content:
        platform, provenance = "Note", "note"
        title = title or content.splitlines()[0][:100]
        if body.url:
            source_url, _, _ = normalized_url(body.url)
    elif body.kind == "photo":
        try:
            data = documents.photo_bytes(body.attachment)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        platform, provenance = "Photo", "caption" if content else "image only"
        title = title or "Saved photo"
    elif body.kind == "pdf":
        if not documents.pdf_available():
            raise HTTPException(409, "Install the PDF processing dependency to enable uploads.")
        try:
            data = documents.pdf_bytes(body.attachment)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        mime, platform, provenance = "application/pdf", "PDF", "PDF text"
        title = title or "Saved PDF"
    else:
        raise HTTPException(422, "Enter note text or select a supported capture type.")

    if data is not None:
        file_hash = hashlib.sha256(data).hexdigest()
        with db() as conn:
            owner = account(conn, request)["id"]
            if body.book is not None:
                owned(conn, "books", owner, body.book)
            if SUPABASE:
                existing = conn.execute("SELECT id FROM items WHERE owner=? AND file_hash=?", (owner,file_hash)).fetchone()
            else:
                existing = conn.execute(
                    """SELECT id FROM items WHERE owner=? AND
                       (file_hash=? OR (file_hash IS NULL AND kind=? AND attachment=?))
                       ORDER BY id LIMIT 1""", (owner,file_hash,body.kind,data)).fetchone()
            if existing:
                return {"id":existing["id"],"duplicate":True}
        if body.kind == "photo":
            try:
                mime, data = documents.normalize_image(data)
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
        if body.kind == "pdf":
            try:
                pages = documents.read_pdf(data)
            except ValueError as error:
                raise HTTPException(422,str(error)) from None
            content = "\n\n".join(page["text"] for page in pages if page["text"])
            provenance = "pdf text" if content else "pdf without text"

    now = int(time.time())
    job = "queued" if url and os.getenv("LINK_NOTES_METADATA") == "1" and platform in {"Web","YouTube"} else "ready"
    with db() as conn:
        if client_id:
            conn.execute("BEGIN IMMEDIATE")
        owner = account(conn, request)["id"]
        if client_id:
            if not hmac.compare_digest(body.capture_scope, capture_scope(conn, owner)):
                raise HTTPException(403, "This capture belongs to a different account.")
            receipt = conn.execute(
                "SELECT payload_digest,item,duplicate FROM capture_receipts WHERE owner=? AND capture_id=?", (owner,client_id)
            ).fetchone()
            if receipt:
                if receipt["payload_digest"] != payload_digest:
                    raise HTTPException(409, "This capture ID was already used for different content.")
                return {"id":receipt["item"],"duplicate":bool(receipt["duplicate"]),"replayed":True}
        if body.book is not None:
            owned(conn, "books", owner, body.book)
        if PUBLIC_ORIGIN:
            count, files = conn.execute(
                "select count(*) as items,count(attachment_key) as files from items where owner=?", (owner,)
            ).fetchone().values()
            if count >= 1000 or (data is not None and files >= 20):
                raise HTTPException(409, "Library quota reached. Remove a saved item or attachment before adding more.")
        review_at = now + review_days(conn,owner)[0] * DAY
        values = (owner,body.book,body.kind,title,url,platform,content,provenance,extractive(content),
                  ", ".join(ai.suggested_tags(content)))
        if SUPABASE:
            key,checksum = SUPABASE.store(owner,mime,data)
            inserted = conn.execute(
                """INSERT INTO items(owner,book,kind,title,url,platform,content,provenance,summary,tags,
                      created,review_at,mime,attachment_key,attachment_sha256,job,file_hash,source_url)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING RETURNING id""",
                (*values,utc_stamp(now),utc_stamp(review_at),mime,key,checksum,job,file_hash,source_url)).fetchone()
        else:
            inserted = conn.execute(
                """INSERT INTO items(owner,book,kind,title,url,platform,content,provenance,summary,tags,
                      created,review_at,mime,attachment,job,file_hash,source_url)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING RETURNING id""",
                (*values,now,review_at,mime,data,job,file_hash,source_url)).fetchone()
        if not inserted:
            duplicate = conn.execute(
                "SELECT id,content FROM items WHERE owner=? AND (url=? OR file_hash=?)",(owner,url,file_hash)
            ).fetchone()
            if client_id:
                if content and content != duplicate["content"]:
                    raise HTTPException(409, "This URL is already saved. Change the capture to a note to keep your text.")
                conn.execute("INSERT INTO capture_receipts VALUES(?,?,?,?,?)",(owner,client_id,payload_digest,duplicate["id"],True))
            return {"id":duplicate["id"],"duplicate":True}
        identifier = inserted[0]
        if pages:
            conn.executemany("INSERT INTO pdf_pages(item_id,page,text) VALUES(?,?,?)",
                             [(identifier,page["page"],page["text"]) for page in pages if page["text"]])
        if client_id:
            conn.execute("INSERT INTO capture_receipts VALUES(?,?,?,?,?)",(owner,client_id,payload_digest,identifier,False))
        return {"id":identifier,"duplicate":False}


@app.patch("/api/items/{identifier}", status_code=204)
def edit_item(identifier: int, body: ItemEdit, request: Request):
    changes = body.model_dump(exclude_unset=True)
    if any(value is None for key, value in changes.items() if key != "book"):
        raise HTTPException(422, "A field cannot be empty.")
    if "state" in changes and changes["state"] not in {"unread", "read", "done"}:
        raise HTTPException(422, "Invalid reading status.")
    if "provenance" in changes and changes["provenance"] not in {"note", "caption", "transcript"}:
        raise HTTPException(422, "Invalid source type.")
    if "provenance" in changes:
        changes["source_url"] = None
    if "content" in changes and "summary" not in changes:
        changes["summary"] = extractive(changes["content"])
    with db() as conn:
        owner = account(conn, request)["id"]
        stored = conn.execute("SELECT kind,content,provenance,ocr_text FROM items WHERE id=? AND owner=?",
                              (identifier,owner)).fetchone()
        if stored is None:
            raise HTTPException(404, "This item could not be found.")
        if changes.get("book") is not None:
            owned(conn, "books", owner, changes["book"])
        if "content" in changes and changes["content"] != stored["content"]:
            if stored["kind"] == "pdf" or stored["ocr_text"]:
                raise HTTPException(422, "Extracted attachment text is read-only.")
            if "provenance" not in changes:
                changes["provenance"] = {"link":"caption", "note":"note", "photo":"caption"}[stored["kind"]]
            if stored["kind"] != "note":
                changes["source_url"] = None
            conn.execute("DELETE FROM ai_cache WHERE owner=?", (owner,))
        if changes:
            assignments = ",".join(f"{key}=?" for key in changes)
            conn.execute(f"UPDATE items SET {assignments} WHERE id=? AND owner=?", (*changes.values(), identifier, owner))


@app.delete("/api/items/{identifier}", status_code=204)
def delete_item(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        owned(conn, "items", owner, identifier)
        conn.execute("DELETE FROM items WHERE id=? AND owner=?", (identifier, owner))
        conn.execute("DELETE FROM ai_cache WHERE owner=?", (owner,))


@app.get("/api/items/{identifier}/attachment")
def attachment(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        row = blob_row(conn,request,identifier,owner,"attachment","mime")
        if not row or not row["blob"]:
            raise HTTPException(404, "Attachment unavailable.")
        headers = {"Content-Disposition":'attachment; filename="saved.pdf"'} if row["mime"] == "application/pdf" else {}
        return Response(row["blob"], media_type=row["mime"], headers=headers)


def blob_row(conn,request,identifier,owner,field,columns):
    selection = f"{field}_key,{field}_sha256" if SUPABASE else f"{field} AS blob"
    row = conn.execute(f"SELECT {columns},{selection} FROM items WHERE id=? AND owner=?", (identifier,owner)).fetchone()
    if row and SUPABASE:
        row["blob"] = SUPABASE.read(row[f"{field}_key"],row[f"{field}_sha256"],
                                    token=request.state.supabase_account[2])
    return row


@app.post("/api/items/{identifier}/ocr",status_code=204)
def screenshot_ocr(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        row = blob_row(conn,request,identifier,owner,"attachment","kind,content,ocr_text")
    if not row:
        raise HTTPException(404,"This item could not be found.")
    if row["kind"] != "photo" or not row["blob"]:
        raise HTTPException(422,"OCR requires a saved screenshot.")
    if row["ocr_text"]:
        return
    engine = documents.ocr_engine()
    if not engine:
        raise HTTPException(409,"Install local Tesseract with English language data to use screenshot OCR.")
    try:
        text = documents.read_screenshot(row["blob"],engine)
    except ValueError as error:
        raise HTTPException(422,str(error)) from None
    caption = row["content"].strip()
    source = "screenshot OCR and caption" if caption else "screenshot OCR"
    # Keep the whole caption within the existing editable-source size budget.
    separator = "\n\nManual caption: " if caption else ""
    snippet = text[:max(0, 30000 - len(caption) - len(separator))]
    content = snippet + separator + caption if snippet else caption
    with db() as conn:
        cursor = conn.execute(
            """UPDATE items SET ocr_text=?,content=?,summary=?,provenance=?,
               tags=CASE WHEN tags='' THEN ? ELSE tags END
               WHERE id=? AND owner=? AND content=? AND ocr_text=''""",
            (text,content,extractive(content),source,", ".join(ai.suggested_tags(content)),identifier,owner,row["content"]),
        )
        if not cursor.rowcount:
            raise HTTPException(409,"This item changed during OCR. Reload it and try again.")
        conn.execute("DELETE FROM ai_cache WHERE owner=?",(owner,))



@app.post("/api/items/{identifier}/import-source", status_code=204)
def import_source(identifier: int, body: AuthorizedSource, request: Request):
    token = body.token.get_secret_value()
    if not re.fullmatch(r"[!-~]{5,4096}", token):
        raise HTTPException(422, "Enter a valid access token.")
    with db() as conn:
        owner = account(conn, request)["id"]
        row = conn.execute("SELECT id,url,platform,content,title FROM items WHERE id=? AND owner=?",
                           (identifier, owner)).fetchone()
    if not row:
        raise HTTPException(404, "This item could not be found.")
    readers = {"YouTube":source_import.youtube_transcript, "LinkedIn":source_import.linkedin_post,
               "Instagram":source_import.instagram_caption}
    if row["platform"] not in readers:
        raise HTTPException(422, "This item does not have an authorized source integration.")
    try:
        provenance, content, url, title = readers[row["platform"]](row["url"], token, body.reference.strip())
    except (ValueError, OSError, TypeError, KeyError, AttributeError):
        raise HTTPException(422, "The platform did not return a matching authorized source. Check the access and reference.")
    with db() as conn:
        cursor = conn.execute(
            """UPDATE items SET content=?,provenance=?,source_url=?,summary=?,job='ready',
               tags=CASE WHEN tags='' THEN ? ELSE tags END,
               title=CASE WHEN title=? AND ?<>'' THEN ? ELSE title END
               WHERE id=? AND owner=? AND content=?""",
            (content, provenance, url, extractive(content), ", ".join(ai.suggested_tags(content)), urlsplit(row["url"]).hostname, title, title,
             identifier, owner, row["content"]),
        )
        if not cursor.rowcount:
            raise HTTPException(409, "The item changed during import. Reload it and try again.")
        conn.execute("DELETE FROM ai_cache WHERE owner=?", (owner,))


@app.post("/api/items/{identifier}/retry", status_code=204)
def retry_metadata(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        owned(conn, "items", owner, identifier)
        if os.getenv("LINK_NOTES_METADATA") != "1":
            raise HTTPException(409, "Enable metadata processing in local settings first.")
        cursor = conn.execute(
            """UPDATE items SET job='queued' WHERE id=? AND owner=?
               AND platform IN ('Web','YouTube') AND job='failed'""", (identifier, owner)
        )
        if not cursor.rowcount:
            raise HTTPException(409, "Only failed website or YouTube jobs can be retried.")


@app.get("/api/items/{identifier}/thumbnail")
def item_thumbnail(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        row = blob_row(conn,request,identifier,owner,"thumbnail","thumbnail_mime")
    if not row or not row["blob"]:
        raise HTTPException(404, "Thumbnail unavailable.")
    return Response(row["blob"], media_type=row["thumbnail_mime"])


@app.post("/api/items/{identifier}/review/{action}", status_code=204)
def review(identifier: int, action: str, request: Request):
    if action not in {"snooze", "dismiss", "done"}:
        raise HTTPException(422, "Invalid review action.")
    with db() as conn:
        owner = account(conn, request)["id"]
        row = conn.execute("SELECT review_step,created FROM items WHERE id=? AND owner=?", (identifier, owner)).fetchone()
        if not row:
            raise HTTPException(404, "This item could not be found.")
        step = row["review_step"]
        if action == "done":
            conn.execute("UPDATE items SET state='done' WHERE id=? AND owner=?", (identifier, owner))
        elif action == "snooze":
            conn.execute("UPDATE items SET review_at=? WHERE id=? AND owner=?", (db_stamp(int(time.time()) + DAY), identifier, owner))
        else:
            step = min(3, step + 1)
            offset = review_days(conn,owner)[min(step,2)]
            conn.execute("UPDATE items SET review_step=?,review_at=? WHERE id=? AND owner=?",
                         (step, db_stamp(max(row["created"] + offset * DAY, int(time.time()) + DAY)), identifier, owner))


def db_stamp(epoch):
    return utc_stamp(epoch) if SUPABASE else epoch


def scoped_items(conn, owner, book=None):
    return [dict(row) for row in conn.execute(
        f"SELECT {ITEM_COLUMNS} FROM items WHERE owner=?" + (" AND book=?" if book is not None else "") + " ORDER BY id DESC",
        (owner,book) if book is not None else (owner,),
    )]


@app.post("/api/ask")
def ask(body: Question, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        if body.book is not None:
            owned(conn, "books", owner, body.book)
        candidates = [row for row in scoped_items(conn, owner, body.book) if row["content"].strip()]
    query = ai.features(body.question)
    citations = []
    for row in ai.rank(db, owner, body.question, candidates, 4):
        page = None
        if row["kind"] == "pdf":
            with db() as conn:
                if SUPABASE:
                    conn.scope(owner)
                sources = conn.execute(
                    """SELECT p.page,p.text FROM pdf_pages p JOIN items i ON i.id=p.item_id
                       WHERE p.item_id=? AND i.owner=? ORDER BY p.page""",(row["id"],owner)
                ).fetchall()
            passages = [(entry["page"],text) for entry in sources for text in ai.excerpts(entry["text"])]
            if not passages:
                continue
            page,best = max(passages,key=lambda passage:ai.cosine(query,ai.features(passage[1])))
            if not ai.cosine(query,ai.features(best)):
                continue
        else:
            passages = ai.excerpts(row["content"]) + ai.excerpts(row["ocr_text"])
            best = max(passages, key=lambda text: ai.cosine(query, ai.features(text)))
        citation = {"id":row["id"],"title":row["title"],"excerpt":best[:420],
                    "provenance":row["provenance"],"url":row["source_url"] or row["url"]}
        if page is not None:
            citation["page"] = page
        citations.append(citation)
    result = ai.answer(db, owner, body.question, citations)
    result["message"] = ("Relevant excerpts from your saved sources." if result["citations"] else
                         "There is insufficient saved information to answer this question.")
    return result


@app.post("/api/search")
def semantic_search(body: Question, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        if body.book is not None:
            owned(conn, "books", owner, body.book)
        items = scoped_items(conn, owner, body.book)
    if body.inbox_only:
        items = [row for row in items if row["book"] is None]
    return {"ids": [row["id"] for row in ai.rank(db, owner, body.question, items)]}


@app.get("/api/inbox/suggestions")
def inbox_suggestions(request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        books = [dict(row) for row in conn.execute(
            "SELECT id,title,description FROM books WHERE owner=? AND NOT archived ORDER BY id", (owner,)
        )]
        inbox = conn.execute(
            "SELECT id,title,content,tags FROM items WHERE owner=? AND book IS NULL ORDER BY id DESC LIMIT 100", (owner,)
        ).fetchall()
    book_vectors = [(book,ai.features(book["title"] + " " + book["description"])) for book in books]
    suggestions = {}
    for item in inbox:
        if not book_vectors:
            break
        vector = ai.features(item["title"]+" "+item["tags"]+" "+item["content"][:2500])
        book, score = max(((book,ai.cosine(vector,features)) for book,features in book_vectors), key=lambda pair:pair[1])
        if score >= 0.18:
            suggestions[item["id"]] = {"id":book["id"],"title":book["title"]}
    return {"suggestions":suggestions}


@app.post("/api/items/{identifier}/insights")
def item_insights(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        owned(conn, "items", owner, identifier)
        items = scoped_items(conn, owner)
        books = [dict(row) for row in conn.execute(
            "SELECT id,title,description FROM books WHERE owner=? AND NOT archived", (owner,)
        )]
    item = next(row for row in items if row["id"] == identifier)
    result = ai.analyze(db, owner, item)
    result["duplicates"] = [{"id":row["id"],"title":row["title"]} for row in items
                            if row["id"]!=identifier and ai.near_duplicate(item["content"],row["content"])][:4]
    result["source"] = {"type":item["provenance"], "url":item["source_url"] or item["url"]}
    query = item["title"] + " " + item["content"][:1800]
    result["related"] = [{"id":row["id"], "title":row["title"]} for row in
                         ai.rank(db, owner, query, [row for row in items if row["id"] != identifier], 4)]
    vector = ai.features(query)
    suggestions = sorted(
        ((ai.cosine(vector, ai.features(row["title"] + " " + row["description"])), row) for row in books),
        key=lambda pair:pair[0], reverse=True,
    )
    result["books"] = [{"id":row["id"],"title":row["title"]} for score,row in suggestions[:3]
                       if score > 0.04 and row["id"] != item["book"]]
    return result


@app.get("/api/books/{identifier}/brief")
def book_brief(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        owned(conn, "books", owner, identifier)
        items = scoped_items(conn, owner, identifier)
    from collections import Counter
    categories = Counter()
    for row in items:
        categories.update(ai.local_analysis(row["content"])["tags"])
    return {"mode":"extractive", "total":len(items),
            "unread":sum(row["state"] == "unread" for row in items),
            "completed":sum(row["state"] == "done" for row in items),
            "themes":[word for word,_ in categories.most_common(6)],
            "recent":[{"id":row["id"],"title":row["title"]} for row in items[:4]]}


def study_cards(conn, owner, book):
    owned(conn, "books", owner, book)
    selected = conn.execute(
        """SELECT id,kind,title,content FROM items
           WHERE owner=? AND book=? AND content<>'' ORDER BY id DESC LIMIT 24""",(owner,book)
    ).fetchall()
    sources = []
    for item in selected:
        source = {"id":item["id"], "title":item["title"]}
        if item["kind"] == "pdf":
            pages = conn.execute("SELECT page,text FROM pdf_pages WHERE item_id=? ORDER BY page LIMIT 12",
                                 (item["id"],)).fetchall()
            sources.extend({**source,"page":row["page"],"text":row["text"]} for row in pages)
        else:
            sources.append({**source,"text":item["content"]})
    return study.questions(sources)


@app.get("/api/books/{identifier}/study")
def get_study(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        cards = study_cards(conn, owner, identifier)
        progress = {row["question"]:dict(row) for row in conn.execute(
            "SELECT question,attempts,correct,reviews FROM study_progress WHERE owner=? AND book=?", (owner,identifier)
        )}
    return {"mode":"extractive","cards":[{
        "id":card["id"], "prompt":card["prompt"], "options":card["options"],
        "progress":progress.get(card["id"], {"attempts":0,"correct":0,"reviews":0}),
    } for card in cards]}


@app.post("/api/books/{identifier}/study")
def grade_study(identifier: int, body: StudyResponse, request: Request):
    if body.mode not in {"quiz","flashcard"}:
        raise HTTPException(422,"Choose quiz or flashcard mode.")
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        owner = account(conn, request)["id"]
        card = next((card for card in study_cards(conn,owner,identifier) if card["id"] == body.question),None)
        if card is None:
            raise HTTPException(404,"This card is no longer available. Reopen study practice.")
        quiz = body.mode == "quiz"
        if quiz and body.answer not in card["options"]:
            raise HTTPException(422,"Choose one of the available answers.")
        correct = body.answer == card["answer"] if quiz else None
        conn.execute(
            """INSERT INTO study_progress(book,owner,question,attempts,correct,reviews) VALUES(?,?,?,?,?,?)
               ON CONFLICT(owner,book,question) DO UPDATE SET attempts=study_progress.attempts+excluded.attempts,
               correct=study_progress.correct+excluded.correct,reviews=study_progress.reviews+excluded.reviews""",
            (identifier,owner,card["id"],int(quiz),int(bool(correct)),int(not quiz)),
        )
        progress = conn.execute(
            "SELECT attempts,correct,reviews FROM study_progress WHERE owner=? AND book=? AND question=?",
            (owner,identifier,card["id"]),
        ).fetchone()
    return {"answer":card["answer"],"correct":correct,"citation":card["citation"],"progress":dict(progress)}


@app.post("/api/tasks", status_code=201)
def create_task(body: Task, request: Request):
    with db() as conn:
        identifier = conn.execute("INSERT INTO tasks(owner,title,due,done,priority) VALUES(?,?,?,?,?) RETURNING id",
                                  (account(conn, request)["id"],body.title.strip(),db_due(body.due),
                                   body.done,body.priority or "normal")).fetchone()[0]
        return {"id": identifier}


@app.put("/api/tasks/{identifier}", status_code=204)
def edit_task(identifier: int, body: Task, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        owned(conn, "tasks", owner, identifier)
        conn.execute("UPDATE tasks SET title=?,due=?,done=?,priority=COALESCE(?,priority) WHERE id=? AND owner=?",
                     (body.title.strip(), db_due(body.due), body.done,body.priority,identifier,owner))


def db_due(due):
    return due if SUPABASE else due.isoformat() if due else ""


@app.delete("/api/tasks/{identifier}", status_code=204)
def delete_task(identifier: int, request: Request):
    with db() as conn:
        owner = account(conn, request)["id"]
        owned(conn, "tasks", owner, identifier)
        conn.execute("DELETE FROM tasks WHERE id=? AND owner=?", (identifier, owner))


@app.post("/api/demo", status_code=201)
def demo(response: Response):
    if PUBLIC_ORIGIN:
        raise HTTPException(404, "Demo is unavailable.")
    if SUPABASE:
        email = secrets.token_hex(12) + "@demo.invalid"
        password = secrets.token_urlsafe(24)
        owner = SUPABASE.create_user(email,password)
        try:
            tokens = SUPABASE.tokens("password",{"email":email,"password":password})
            with db() as conn:
                identifier = conn.execute("INSERT INTO profiles(owner,name) VALUES(?,?) RETURNING runtime_id",
                                          (owner,"Alex · Demo")).fetchone()[0]
                hosted_session(conn,response,owner,tokens)
                conn.scope(owner,write=True)
                seed_demo(conn,owner)
        except Exception:
            SUPABASE.delete_user(owner)
            raise
        return {"id":identifier}
    with db() as conn:
        owner = conn.execute("INSERT INTO users(email,name,password) VALUES(?,?,?)",
                             (secrets.token_hex(12) + "@demo.invalid", "Alex · Demo", "00" * 16 + ":" + "0" * 128)).lastrowid
        seed_demo(conn,owner)
        issue_session(conn, response, owner)
    return {"id":owner}


def seed_demo(conn,owner):
    from demo import BOOKS, SAVES
    now = int(time.time())
    books = [conn.execute("INSERT INTO books(title,description,color,owner,pinned) VALUES(?,?,?,?,?) RETURNING id",
                          (*entry,owner,index == 0)).fetchone()[0] for index,entry in enumerate(BOOKS)]
    for book,title,content,tags,state,hours in SAVES:
        created = now - hours * 3600
        conn.execute(
            """INSERT INTO items(owner,book,kind,title,platform,content,provenance,summary,tags,state,created,review_at)
               VALUES(?,?,'note',?,'Note',?,'note',?,?,?,?,?)""",
            (owner,books[book] if book is not None else None,title,content,extractive(content),tags,state,
             db_stamp(created),db_stamp(created+DAY)))
    conn.execute("INSERT INTO tasks(owner,title,due) VALUES(?,?,?)",
                 (owner,"Practice an interview story",db_due(date.fromtimestamp(now+3*DAY))))
