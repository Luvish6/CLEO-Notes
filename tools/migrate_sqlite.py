"""Rehearsal-only SQLite importer. All destinations must be loopback."""
import argparse
import hashlib
import ipaddress
import json
import os
import re
import sqlite3
import ssl
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
BUCKET = "link-notes-private"
MIGRATIONS = ROOT / "migrations/postgres"
TABLES = ("profiles","books","items","tasks","pdf_pages","study_progress","travel_suggestions",
          "travel_places","travel_stops","capture_scopes","capture_receipts")
IDENTITIES = ("books","items","tasks","travel_suggestions","travel_places")
LOCK = 42908008


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    def encode(entry):
        if isinstance(entry, datetime):
            return entry.astimezone(UTC).isoformat()
        if isinstance(entry, (UUID, date)):
            return str(entry)
        raise TypeError(type(entry).__name__)
    return json.dumps(value, default=encode, ensure_ascii=False, sort_keys=True, separators=(",",":"))


def loopback(host):
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def connect(dsn):
    params = conninfo_to_dict(dsn)
    chosen = params.get("host","")
    if not loopback(chosen) or params.get("service") or not loopback(params.get("hostaddr", chosen)):
        raise ValueError("Use an explicit loopback PostgreSQL address and no service alias.")
    conn = psycopg.connect(dsn, autocommit=True, row_factory=dict_row, connect_timeout=8)
    if not loopback(conn.execute("select host(inet_server_addr()) as address").fetchone()["address"]):
        conn.close()
        raise ValueError("PostgreSQL is not listening on a loopback address.")
    return conn


@dataclass
class Object:
    key: str
    mime: str
    data: bytes

    @property
    def checksum(self):
        return sha(self.data)


@dataclass
class Snapshot:
    rows: dict
    identities: dict
    objects: list
    fingerprint: str


def load_snapshot(filename, mapping):
    path = Path(filename).resolve(strict=True)
    ids = {int(key):UUID(value) for key,value in mapping.items()}
    if not ids or len(ids) != len(mapping) or len(set(ids.values())) != len(ids):
        raise ValueError("Provide a one-to-one mapping of local account IDs to Auth UUIDs.")
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as source, closing(sqlite3.connect(":memory:")) as conn:
        source.backup(conn)
        conn.row_factory = sqlite3.Row
        if conn.execute("pragma user_version").fetchone()[0] != 8:
            raise ValueError("The snapshot must use SQLite migration 008.")
        if conn.execute("pragma quick_check").fetchone()[0] != "ok" or conn.execute("pragma foreign_key_check").fetchone():
            raise ValueError("The source snapshot failed SQLite integrity checks.")
        users = {row["id"]:dict(row) for row in conn.execute("select id,email,name,review_days from users")
                 if not row["email"].casefold().endswith("@demo.invalid")}
        if set(users) != set(ids):
            raise ValueError("Map every non-demo source account and omit demo accounts.")
        rows = {table:[] for table in TABLES}
        objects = []
        rows["profiles"] = [
            {"owner":ids[user],"name":row["name"],"review_days":list(map(int,row["review_days"].split(",")))}
            for user,row in sorted(users.items())
        ]
        book_owners = dict(conn.execute("select id,owner from books"))
        item_owners = dict(conn.execute("select id,owner from items"))
        files = {"attachment":("mime","attachment_sha256"),"thumbnail":("thumbnail_mime","thumbnail_sha256")}
        for table in TABLES[1:]:
            for original in conn.execute(f"select * from {table}"):
                row = dict(original)
                if table == "pdf_pages":
                    owner = item_owners[row["item_id"]]
                elif table in ("travel_suggestions","travel_places","travel_stops"):
                    owner = book_owners[row["book"]]
                else:
                    owner = row["owner"]
                if owner not in ids:
                    continue
                row["owner"] = ids[owner]
                for flag in {"books":("pinned","archived"),"items":("favorite",),"tasks":("done",),
                             "travel_places":("visited",),"capture_receipts":("duplicate",)}.get(table,()):
                    if row[flag] not in (0,1):
                        raise ValueError(f"Invalid Boolean in {table}.")
                    row[flag] = bool(row[flag])
                if table == "items":
                    for stamp in ("created","review_at"):
                        row[stamp] = datetime.fromtimestamp(row[stamp],UTC)
                    for field,(mime_column,checksum_column) in files.items():
                        blob = row.pop(field)
                        checksum = sha(blob) if blob is not None else None
                        if field == "attachment" and row["file_hash"] and checksum != row["file_hash"]:
                            raise ValueError("A source attachment does not match its recorded checksum.")
                        object_key = None
                        if blob is not None:
                            mime = row[mime_column]
                            if mime not in {"image/png","image/jpeg","image/webp","application/pdf"} or not 0 < len(blob) <= 5*1024*1024:
                                raise ValueError("A source object exceeds the private bucket limits.")
                            object_key = f"{ids[owner]}/cleo-legacy/{row['id']}/{field}-{checksum}"
                            objects.append(Object(object_key,mime,blob))
                        row[field+"_key"] = object_key
                        row[checksum_column] = checksum
                if table == "tasks":
                    row["due"] = date.fromisoformat(row["due"]) if row["due"] else None
                if table == "capture_receipts":
                    row["capture_id"] = UUID(row["capture_id"])
                rows[table].append(row)
    fingerprint = sha(canonical({table:sorted(map(canonical,entries)) for table,entries in rows.items()}).encode())
    return Snapshot(rows,{ids[user]:row["email"] for user,row in users.items()},objects,fingerprint)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


class SupabaseStorage:
    def __init__(self,url,key,*,hosted_project_ref=None):
        parsed = urlsplit(url)
        if hosted_project_ref is not None:
            if not re.fullmatch(r"[a-z0-9]{20}",hosted_project_ref) or url.rstrip("/") != f"https://{hosted_project_ref}.supabase.co" or parsed.path not in {"","/"}:
                raise ValueError("Use the exact HTTPS project origin for the approved project reference.")
            if not re.fullmatch(r"sb_secret_[A-Za-z0-9_-]+",key):
                raise ValueError("CLEO_SUPABASE_SERVICE_KEY must be a current Supabase secret key.")
        elif parsed.scheme not in {"http","https"} or not loopback(parsed.hostname or "") or parsed.username is not None or parsed.path not in {"","/"} or parsed.query or parsed.fragment:
            raise ValueError("The Storage gateway must be an explicit loopback origin.")
        if not key:
            raise ValueError("Supply the local service-role key through the environment.")
        self.url = url.rstrip("/")+"/storage/v1/object"
        self.admin_headers = {"apikey":key}
        if not key.startswith("sb_secret_"):
            self.admin_headers["Authorization"] = "Bearer " + key
        self.opener = build_opener(ProxyHandler({}),NoRedirect(),HTTPSHandler(context=ssl.create_default_context()))

    def request(self,method,path,body=None,headers=None):
        request = Request(self.url+path,data=body,method=method,
                          headers={**self.admin_headers,**(headers or {})})
        try:
            with self.opener.open(request,timeout=12) as response:
                return response.read(5*1024*1024+1)
        except HTTPError as issue:
            # Supabase Storage v3/v4 can report missing objects as 400 or 404.
            if method == "GET" and issue.code in {400,404}:
                try:
                    error = json.loads(issue.read(4096))
                except (ValueError,OSError):
                    error = {}
                if issue.code == 404 or str(error.get("statusCode", "")) == "404":
                    return None
            raise ValueError(f"Storage rejected {method} (HTTP {issue.code}).") from None

    def get(self,key):
        return self.request("GET","/authenticated/"+BUCKET+"/"+quote(key))

    def put(self,obj):
        self.request("POST","/"+BUCKET+"/"+quote(obj.key),obj.data,
                     {"Content-Type":obj.mime,"x-upsert":"false"})

    def delete(self,key):
        self.request("DELETE","/"+BUCKET,json.dumps({"prefixes":[key]}).encode(),{"Content-Type":"application/json"})


def bootstrap(conn, install):
    if not install and not conn.execute("select to_regclass('cleo_migration.versions') as ledger").fetchone()["ledger"]:
        raise ValueError("This destination has no migration journal.")
    changed = False
    if install:
        conn.execute("create schema if not exists cleo_migration")
        conn.execute("revoke all on schema cleo_migration from public,anon,authenticated")
        conn.execute("""create table if not exists cleo_migration.versions(
            filename text primary key,checksum text not null);
            create table if not exists cleo_migration.runs(
            fingerprint text primary key,state text not null
              check(state in ('uploading','committed','rolling_back','rolled_back')));""")
    for path in sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql")):
        data = path.read_bytes()
        checksum = sha(data.replace(b"\r\n",b"\n"))
        saved = conn.execute("select checksum from cleo_migration.versions where filename=%s",(path.name,)).fetchone()
        if saved and saved["checksum"] != checksum:
            raise ValueError("A destination migration checksum changed.")
        if not saved:
            if not install:
                raise ValueError("The destination schema is not at this runner's migration version.")
            with conn.transaction():
                conn.execute(data.decode("utf-8"))
                conn.execute("insert into cleo_migration.versions values(%s,%s)",(path.name,checksum))
            changed = True
    if changed:
        conn.execute("notify pgrst, 'reload schema'")


def verify_identities(conn,snapshot):
    for owner,email in snapshot.identities.items():
        user = conn.execute("select email,email_confirmed_at from auth.users where id=%s",(owner,)).fetchone()
        if not user or not user["email_confirmed_at"] or (user["email"] or "").casefold() != email.casefold():
            raise ValueError("An Auth identity is missing, unverified or mapped to the wrong email.")


def relation(table):
    return sql.Identifier("link_notes",table)


def reconcile_rows(conn,snapshot):
    counts = {}
    for table,expected in snapshot.rows.items():
        actual = conn.execute(sql.SQL("select * from {}").format(relation(table))).fetchall()
        if sorted(map(canonical,actual)) != sorted(map(canonical,expected)):
            raise ValueError(f"Destination rows differ in {table}. Preserve the database and review the drift.")
        counts[table] = len(actual)
    return counts


def verify_objects(storage,snapshot,allow_missing=False):
    count = 0
    for obj in snapshot.objects:
        data = storage.get(obj.key)
        if data is None and allow_missing:
            continue
        if data is None or sha(data) != obj.checksum:
            raise ValueError("A destination object is missing or has a different checksum.")
        count += 1
    return count


def status(conn,snapshot):
    row = conn.execute("select state from cleo_migration.runs where fingerprint=%s",
                       (snapshot.fingerprint,)).fetchone()
    return row["state"] if row else None


def set_status(conn,snapshot,state):
    conn.execute("""insert into cleo_migration.runs values(%s,%s)
                    on conflict(fingerprint) do update set state=excluded.state""",(snapshot.fingerprint,state))


def empty_target(conn):
    for table in TABLES:
        if conn.execute(sql.SQL("select 1 from {} limit 1").format(relation(table))).fetchone():
            raise ValueError("Destination app tables already contain data. No rows were overwritten.")


def migrate(conn,storage,snapshot,operation):
    if not conn.execute("select pg_try_advisory_lock(%s) as locked",(LOCK,)).fetchone()["locked"]:
        raise ValueError("Another migration is running on this destination.")
    try:
        bootstrap(conn, install=operation == "import")
        state = status(conn,snapshot)
        if operation == "verify" or operation == "import" and state == "committed":
            if state != "committed":
                raise ValueError("There is no committed import for this snapshot.")
            verify_identities(conn,snapshot)
            return {"state":state,"fingerprint":snapshot.fingerprint,"counts":reconcile_rows(conn,snapshot),
                    "verified_files":verify_objects(storage,snapshot)}
        if operation == "rollback":
            if state in {"committed","uploading","rolling_back"}:
                verify_objects(storage,snapshot,allow_missing=state!="committed")
                with conn.transaction():
                    if state == "committed":
                        conn.execute(sql.SQL("lock table {} in access exclusive mode").format(
                            sql.SQL(",").join(map(relation,TABLES))))
                        reconcile_rows(conn,snapshot)
                        for table in reversed(TABLES):
                            conn.execute(sql.SQL("delete from {}").format(relation(table)))
                    set_status(conn,snapshot,"rolling_back")
                for obj in snapshot.objects:
                    if storage.get(obj.key) is not None:
                        storage.delete(obj.key)
                    if storage.get(obj.key) is not None:
                        raise ValueError("A private object was not removed. Retry rollback.")
                set_status(conn,snapshot,"rolled_back")
            elif state != "rolled_back":
                raise ValueError("There is no import to roll back.")
            return {"state":"rolled_back","fingerprint":snapshot.fingerprint}
        if state == "rolling_back" or conn.execute(
            "select 1 from cleo_migration.runs where fingerprint<>%s and state<>'rolled_back'",(snapshot.fingerprint,)
        ).fetchone():
            raise ValueError("Finish or roll back the active import before starting a different one.")
        verify_identities(conn,snapshot)
        empty_target(conn)
        if state != "uploading":
            if any(storage.get(obj.key) is not None for obj in snapshot.objects):
                raise ValueError("Destination object paths already exist. Nothing was overwritten.")
            set_status(conn,snapshot,"uploading")
        for obj in snapshot.objects:
            data = storage.get(obj.key)
            if data is None:
                storage.put(obj)
            elif sha(data) != obj.checksum:
                raise ValueError("An existing uploaded object has a different checksum.")
        files = verify_objects(storage,snapshot)
        with conn.transaction():
            conn.execute(sql.SQL("lock table {} in access exclusive mode").format(
                sql.SQL(",").join(map(relation,TABLES))))
            empty_target(conn)
            for table,rows in snapshot.rows.items():
                if not rows:
                    continue
                keys = tuple(rows[0])
                statement = sql.SQL("insert into {} ({}) values ({})").format(
                    relation(table),sql.SQL(",").join(map(sql.Identifier,keys)),sql.SQL(",").join([sql.Placeholder()]*len(keys)))
                with conn.cursor() as cursor:
                    cursor.executemany(statement,([row[key] for key in keys] for row in rows))
            counts = reconcile_rows(conn,snapshot)
            for table in IDENTITIES:
                sequence = conn.execute("select pg_get_serial_sequence(%s,'id') as seq",("link_notes."+table,)).fetchone()["seq"]
                next_id = conn.execute(sql.SQL("select greatest(coalesce(max(id),0)+1,1) as value from {}")
                                       .format(relation(table))).fetchone()["value"]
                conn.execute(sql.SQL("alter sequence {} restart with {}")
                             .format(sql.Identifier(*sequence.split(".")),sql.Literal(next_id)))
            set_status(conn,snapshot,"committed")
        return {"state":"committed","fingerprint":snapshot.fingerprint,"counts":counts,"verified_files":files}
    finally:
        conn.execute("select pg_advisory_unlock(%s)",(LOCK,))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=("import","verify","rollback"))
    parser.add_argument("--sqlite",required=True)
    parser.add_argument("--identity-map",required=True)
    args = parser.parse_args()
    try:
        snapshot = load_snapshot(args.sqlite,json.loads(Path(args.identity_map).read_text(encoding="utf-8")))
        with connect(os.environ.get("CLEO_MIGRATION_DSN","")) as conn:
            storage = SupabaseStorage(os.environ.get("CLEO_SUPABASE_URL",""),os.environ.get("CLEO_SUPABASE_SERVICE_KEY",""))
            print(json.dumps(migrate(conn,storage,snapshot,args.operation),sort_keys=True))
    except (ValueError,OSError,sqlite3.Error,psycopg.Error) as error:
        # DB error text can contain private values, so expose only the type.
        message = str(error) if isinstance(error, ValueError) else type(error).__name__
        parser.exit(1,f"Migration stopped: {message}\n")


if __name__ == "__main__":
    main()
