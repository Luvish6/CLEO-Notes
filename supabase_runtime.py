"""Server-only Supabase adapters for the existing CLEO API."""
import hashlib
import json
import logging
import os
import re
import ssl
import time
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener
from uuid import UUID

import psycopg
from fastapi import HTTPException
from psycopg import ClientCursor
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

BUCKET = "link-notes-private"
MAX_FILE = 5 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ApiRow(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


def api_rows(cursor):
    row = dict_row(cursor)

    def convert(values):
        result = ApiRow(row(values))
        for key, value in result.items():
            if isinstance(value, datetime):
                result[key] = int(value.timestamp())
            elif isinstance(value, date):
                result[key] = value.isoformat()
            elif isinstance(value, bool):
                result[key] = int(value)
            elif isinstance(value, UUID):
                result[key] = str(value)
            elif key == "due" and value is None:
                result[key] = ""
        return result

    return convert


class Postgres:
    def __init__(self, raw):
        self.raw = raw
        self.owner = None

    def execute(self, sql, args=()):
        if sql in {"BEGIN", "BEGIN IMMEDIATE"}:
            return None  # The surrounding transaction and account lock provide this boundary.
        return self.raw.execute(sql.replace("?", "%s"), args, prepare=False)

    def executemany(self, sql, args):
        cursor = self.raw.cursor()
        cursor.executemany(sql.replace("?", "%s"), args)
        return cursor

    def scope(self, owner, *, write=False):
        if self.owner is None:
            if write:
                self.raw.execute("select pg_advisory_xact_lock(hashtextextended(%s,0))", (owner,))
            self.raw.execute("set local role cleo_runtime_user")
            self.raw.execute("select set_config('request.jwt.claim.sub',%s,true)", (owner,))
            self.owner = owner
        elif self.owner != owner:
            raise HTTPException(403, "This request belongs to a different account.")


class SupabaseRuntime:
    def __init__(self):
        try:
            ref = os.environ["LINK_NOTES_SUPABASE_PROJECT_REF"]
            self.root = os.environ["LINK_NOTES_SUPABASE_URL"].rstrip("/")
            self.public_key = os.environ["LINK_NOTES_SUPABASE_PUBLIC_KEY"]
            self.secret_key = os.environ["LINK_NOTES_SUPABASE_SECRET_KEY"]
            ca = Path(os.environ["LINK_NOTES_SUPABASE_DB_CA"]).resolve(strict=True)
            params = conninfo_to_dict(os.environ["LINK_NOTES_SUPABASE_DSN"])
            if (not re.fullmatch(r"[a-z0-9]{20}", ref)
                or self.root != f"https://{ref}.supabase.co"
                or not re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+", self.public_key)
                or not re.fullmatch(r"sb_secret_[A-Za-z0-9_-]+", self.secret_key)
                or "PGSERVICE" in os.environ
                or params.keys() - {"host", "port", "dbname", "user", "password", "sslmode"}
                or not re.fullmatch(r"(aws|gcp)-[0-9]+-[a-z0-9]+(?:-[a-z0-9]+)+\.pooler\.supabase\.com", params.get("host", ""))
                or params.get("port") != "5432" or params.get("dbname") != "postgres"
                or params.get("user") != f"postgres.{ref}" or not params.get("password")):
                raise ValueError
            ssl.create_default_context(cafile=str(ca))
            self.params = dict(params, sslmode="verify-full", sslrootcert=str(ca), gssencmode="disable",
                               hostaddr="", options="", connect_timeout=8)
        except (KeyError, ValueError, OSError, psycopg.Error):
            raise RuntimeError("Invalid server-side Supabase runtime configuration.") from None
        self.opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=ssl.create_default_context()))

    @contextmanager
    def db(self):
        try:
            with psycopg.connect(**self.params, row_factory=api_rows, cursor_factory=ClientCursor) as conn:
                conn.execute("set local search_path = cleo_runtime, link_notes, pg_catalog")
                yield Postgres(conn)
        except psycopg.Error as issue:
            logging.getLogger(__name__).warning("Supabase database operation failed (%s, %s).",
                                                type(issue).__name__,issue.sqlstate)
            raise HTTPException(503, "Database temporarily unavailable.") from None

    def request(self, path, method="GET", *, data=None, token=None, admin=False, mime="application/json"):
        key = self.secret_key if admin else self.public_key
        headers = {"apikey": key, "Content-Type": mime}
        if token:
            headers["Authorization"] = "Bearer " + token
        if data is not None and mime == "application/json":
            data = json.dumps(data).encode()
        request = Request(self.root + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=12) as response:
                return response.status, response.read(MAX_FILE + 1)
        except HTTPError as error:
            with error:
                body = error.read(4096)
            return error.code, body
        except (OSError, URLError):
            raise HTTPException(503, "Supabase temporarily unavailable.") from None

    def create_user(self, email, password):
        status, data = self.request("/auth/v1/admin/users", "POST",
                                    data={"email":email, "password":password, "email_confirm":True}, admin=True)
        if status not in {200, 201}:
            if status == 422 and json.loads(data).get("error_code") in {"email_exists", "user_already_exists"}:
                raise HTTPException(409, "An account already uses this email.")
            if status in {400, 422}:
                raise HTTPException(422, "Supabase rejected the account credentials.")
            raise HTTPException(503, "Registration temporarily unavailable.")
        return str(UUID(json.loads(data)["id"]))

    def allow_request(self, key, limit):
        window = int(time.time()) // 60
        with self.db() as conn:
            conn.execute("delete from request_limits where minute < ?", (window - 1,))
            return conn.execute("""
                insert into request_limits(bucket,minute,hits) values(?,?,1)
                on conflict(bucket,minute) do update set hits=request_limits.hits+1
                where request_limits.hits < ?
                returning hits
            """, (key,window,limit)).fetchone() is not None

    def signup(self, email, password, name):
        status, data = self.request("/auth/v1/signup", "POST",
                                    data={"email":email,"password":password,"data":{"name":name}})
        if status in {200,201}:
            if json.loads(data).get("access_token"):
                raise HTTPException(503, "Email confirmation must be enabled.")
            return
        if status in {400,422}:
            raise HTTPException(422, "Registration could not be completed.")
        raise HTTPException(503, "Registration temporarily unavailable.")

    def recover(self, email):
        status, _ = self.request("/auth/v1/recover", "POST", data={"email":email})
        if status not in {200,204,400,404,422,429}:
            raise HTTPException(503, "Password recovery temporarily unavailable.")

    def consume_email_token(self, token_hash, kind, password=None):
        status, raw = self.request("/auth/v1/verify", "POST", data={"type":kind,"token_hash":token_hash})
        if status != 200:
            raise HTTPException(400 if status < 500 else 503, "This link could not be verified. Request a new link.")
        token = json.loads(raw)["access_token"]
        if password is not None:
            owner = str(UUID(self.verified_user(token)["id"]))
            status, _ = self.request("/auth/v1/user", "PUT", data={"password":password}, token=token)
            if status != 200:
                raise HTTPException(422 if status < 500 else 503, "Password update failed. Request a new link.")
            with self.db() as conn:
                conn.execute("delete from sessions where owner=?", (owner,))
        status, _ = self.request("/auth/v1/logout?scope=" + ("global" if password is not None else "local"),
                                 "POST", token=token)
        if status not in {200,204,401}:
            raise HTTPException(503, "The account change could not be confirmed.")

    def delete_user(self, owner):
        status, _ = self.request("/auth/v1/admin/users/" + owner, "DELETE", admin=True)
        if status not in {200, 204, 404}:
            raise HTTPException(503, "Account removal temporarily unavailable.")

    def tokens(self, grant, data):
        status, response = self.request("/auth/v1/token?grant_type=" + grant, "POST", data=data)
        if status in {400, 401, 403}:
            raise HTTPException(401, "Email or password is incorrect." if grant == "password" else "Sign in to continue.")
        if status != 200:
            raise HTTPException(503, "Sign-in temporarily unavailable.")
        return json.loads(response)

    def verified_user(self, access_token):
        status, response = self.request("/auth/v1/user", token=access_token)
        if status in {400, 401, 403}:
            raise HTTPException(401, "Sign in to continue.")
        if status != 200:
            raise HTTPException(503, "Sign-in temporarily unavailable.")
        return json.loads(response)

    def session(self, digest):
        # Serialize refresh token rotation across concurrent requests.
        with self.db() as conn:
            session = conn.execute("select * from sessions where token=? and expires>? for update",
                                   (digest, int(time.time()))).fetchone()
            if not session:
                raise HTTPException(401, "Sign in to continue.")
            access = session["access_token"]
            if session["access_expires"] <= time.time() + 30:
                tokens = self.tokens("refresh_token", {"refresh_token":session["refresh_token"]})
                access = tokens["access_token"]
                conn.execute("update sessions set access_token=?,refresh_token=?,access_expires=? where token=?",
                             (access,tokens["refresh_token"],tokens["expires_at"],digest))
            user = self.verified_user(access)
            if str(UUID(user["id"])) != session["owner"] or user.get("is_anonymous") or not user.get("email"):
                raise HTTPException(401, "Sign in to continue.")
            return session["owner"], user["email"], access

    def store(self, owner, mime, data):
        if not data:
            return None, None
        checksum = hashlib.sha256(data).hexdigest()
        key = owner + "/runtime/" + checksum
        # Record the candidate separately so a rollback or interrupted upload can be swept.
        with self.db() as journal:
            journal.execute("insert into object_cleanup values(?,?) on conflict do nothing", (key,owner))
        path = "/storage/v1/object/" + BUCKET + "/" + quote(key)
        status, body = self.request(path, "POST", data=data, mime=mime, admin=True)
        if status == 409 or (status == 400 and json.loads(body).get("statusCode") in {"409",409}):
            if self.read(key, checksum, admin=True) != data:
                raise HTTPException(503, "An attachment could not be verified.")
        elif status not in {200,201}:
            raise HTTPException(503, "Private storage temporarily unavailable.")
        return key, checksum

    def read(self, key, checksum, *, token=None, admin=False):
        if not key:
            return None
        status, data = self.request("/storage/v1/object/authenticated/" + BUCKET + "/" + quote(key),
                                    token=token, admin=admin)
        if status == 404:
            return None
        if status == 400 and str(json.loads(data).get("statusCode")) == "404":
            return None
        if status != 200 or len(data) > MAX_FILE or hashlib.sha256(data).hexdigest() != checksum:
            raise HTTPException(503, "An attachment could not be verified.")
        return data

    def clean_objects(self):
        try:
            with self.db() as conn:
                pending = conn.execute("select key,owner from object_cleanup order by key limit 20").fetchall()
            for entry in pending:
                with self.db() as conn:
                    key = entry["key"]
                    if not conn.execute("select pg_try_advisory_xact_lock(hashtextextended(?,0))", (entry["owner"],)).fetchone()[0]:
                        continue
                    if not conn.execute("select 1 from object_cleanup where key=?", (key,)).fetchone():
                        continue
                    exists = conn.execute("select 1 from items where attachment_key=? or thumbnail_key=? limit 1", (key,key)).fetchone()
                    if not exists:
                        status, _ = self.request("/storage/v1/object/" + BUCKET, "DELETE",
                                                 data={"prefixes":[key]}, admin=True)
                        if status not in {200,204,404}:
                            continue
                    conn.execute("delete from object_cleanup where key=?", (key,))
        except HTTPException:
            # Retry the durable queue on the next worker iteration.
            pass


def utc_stamp(value):
    return datetime.fromtimestamp(value, timezone.utc)
