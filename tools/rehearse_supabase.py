"""Run the HTTP rehearsal against a fresh, explicitly selected disposable stack."""
import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import ssl
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request
from uuid import UUID

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from migrate_sqlite import BUCKET, SupabaseStorage, connect, load_snapshot, migrate
from migration_fixture import EMAILS, create_fixture
from rehearse_postgres import finish_scenario, scenario


CONFIG = Path(__file__).resolve().parents[1] / ".env.rehearsal"
HOSTED_FIELDS = {
    "CLEO_MIGRATION_DSN", "CLEO_SUPABASE_URL", "CLEO_SUPABASE_PUBLIC_KEY",
    "CLEO_SUPABASE_SERVICE_KEY", "CLEO_SUPABASE_DB_CA",
}


def hosted_config(path, project_ref):
    if not re.fullmatch(r"[a-z0-9]{20}",project_ref):
        raise ValueError("Supply the approved 20-character Supabase project reference.")
    if "PGSERVICE" in os.environ:
        raise ValueError("Unset PGSERVICE to use only the validated Session pooler settings.")
    fields = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key,_,value = line.partition("=")
        if key not in HOSTED_FIELDS or key in fields or not value.strip():
            raise ValueError("Use one nonempty, unquoted KEY=value line per rehearsal field.")
        fields[key] = value.strip()
    if fields.keys() != HOSTED_FIELDS:
        raise ValueError("Fill in all five fields in .env.rehearsal.")

    try:
        params = conninfo_to_dict(fields["CLEO_MIGRATION_DSN"])
    except psycopg.ProgrammingError:
        raise ValueError("CLEO_MIGRATION_DSN is not a valid Session pooler connection string.") from None
    if (params.keys() - {"host","port","dbname","user","password","sslmode"}
        or not re.fullmatch(r"(?:aws|gcp)-[0-9]+-[a-z0-9]+(?:-[a-z0-9]+)+\.pooler\.supabase\.com",params.get("host",""))
        or params.get("port") != "5432" or params.get("dbname") != "postgres"
        or params.get("user") != f"postgres.{project_ref}" or not params.get("password")
        or params.get("sslmode","verify-full") not in {"require","verify-full"}):
        raise ValueError("Use the official Session pooler on port 5432 with the approved project username and database password.")
    if params["password"] in {"[YOUR-PASSWORD]","[YOUR-DATABASE-PASSWORD]"}:
        raise ValueError("Replace the Session pooler password placeholder with the URL-encoded database password.")

    ca = (path.parent / fields["CLEO_SUPABASE_DB_CA"]).resolve()
    try:
        ssl.create_default_context(cafile=str(ca))
    except (OSError,ValueError):
        raise ValueError("CLEO_SUPABASE_DB_CA must point to the downloaded Supabase root certificate.") from None
    params.update(sslmode="verify-full",sslrootcert=str(ca),gssencmode="disable",
                  options="",hostaddr="",connect_timeout=8)
    storage = SupabaseStorage(fields["CLEO_SUPABASE_URL"],fields["CLEO_SUPABASE_SERVICE_KEY"],
                              hosted_project_ref=project_ref)
    public_key = fields["CLEO_SUPABASE_PUBLIC_KEY"]
    if not re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+",public_key):
        raise ValueError("CLEO_SUPABASE_PUBLIC_KEY must be a current Supabase publishable key.")
    return params,Gateway(storage,public_key)


def encode(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=")


def signed_token(payload,secret):
    message = b".".join((encode(b'{"typ":"JWT","alg":"HS256"}'),encode(json.dumps(payload).encode())))
    return (message+b"."+encode(hmac.new(secret.encode(),message,hashlib.sha256).digest())).decode()


class Gateway:
    def __init__(self,storage,public_key):
        self.storage = storage
        self.root = storage.url.removesuffix("/storage/v1/object")
        self.public_key = public_key

    def request(self,path,method="GET",data=None,token=None,admin=False,profile=False):
        headers = dict(self.storage.admin_headers) if admin else {"apikey":self.public_key}
        if token and not admin:
            headers["Authorization"] = "Bearer " + token
        if profile:
            headers["Accept-Profile"] = "link_notes"
        if data is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(data).encode()
        request = Request(self.root+path,data=data,headers=headers,method=method)
        try:
            with self.storage.opener.open(request,timeout=12) as response:
                return response.status,response.read(5*1024*1024+1)
        except HTTPError as error:
            return error.code,b""

    def enroll(self,email):
        password = secrets.token_urlsafe(24)
        status,data = self.request("/auth/v1/admin/users","POST",
                                   {"email":email,"password":password,"email_confirm":True},admin=True)
        if status not in {200,201}:
            raise ValueError(f"Synthetic user enrollment failed (HTTP {status}).")
        identity = json.loads(data)
        owner = str(UUID((identity.get("user") or identity)["id"]))
        return owner,self.sign_in(email,password)

    def sign_in(self,email,password):
        status,data = self.request("/auth/v1/token?grant_type=password","POST",{"email":email,"password":password})
        if status != 200:
            raise ValueError(f"Synthetic sign-in failed (HTTP {status}).")
        return json.loads(data)["access_token"]

    def renew_fixture_session(self,owner,email):
        password = secrets.token_urlsafe(24)
        status,_ = self.request("/auth/v1/admin/users/"+owner,"PUT",{"password":password},admin=True)
        if status != 200:
            raise ValueError(f"Synthetic password rotation failed (HTTP {status}).")
        return self.sign_in(email,password)


def jwt_payload(token):
    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part+"="*(-len(part)%4)))


def verify_http(gateway,snapshot,owners,tokens,secret,*,allow_dashboard_pause=True):
    books = "/rest/v1/books?select=id"
    if secret is None:
        status,_ = gateway.request(books,token=tokens[0],profile=True)
        if allow_dashboard_pause and status in {406,503}:
            input("In the disposable project's Data API settings, add link_notes to Exposed schemas. Press Enter after saving. ")
        # Saving the Data API settings may take a few seconds to reload the cache.
        for _ in range(15):
            status,_ = gateway.request(books,token=tokens[0],profile=True)
            if status == 200:
                break
            if status not in {406,503}:
                break
            time.sleep(2)
        if status != 200:
            raise ValueError(f"The hosted link_notes Data API probe failed (HTTP {status}).")
    assert gateway.request(books,profile=True)[0] in {401,403}
    for token,expected in zip(tokens,(11,12)):
        status,data = gateway.request(books,token=token,profile=True)
        assert status==200 and json.loads(data)==[{"id":expected}]
    for owner,token in zip(owners,tokens):
        status,data = gateway.request("/auth/v1/user",token=token)
        assert status==200 and json.loads(data)["id"]==owner
    for index,obj in enumerate(snapshot.objects):
        endpoint = f"/storage/v1/object/authenticated/{BUCKET}/{quote(obj.key)}"
        assert gateway.request(endpoint,token=tokens[index])==(200,obj.data)
        assert gateway.request(endpoint,token=tokens[1-index])[0] in {400,401,403,404}
        assert gateway.request(endpoint)[0] in {400,401,403,404}
        assert gateway.request(endpoint.replace("/authenticated/","/public/"))[0] in {400,401,403,404}
        gateway.request(f"/storage/v1/object/{BUCKET}","DELETE",{"prefixes":[obj.key]},token=tokens[1-index])
        assert gateway.request(endpoint,token=tokens[index])==(200,obj.data)

    invalid = tokens[0].rsplit(".",1)[0]+".aW52YWxpZA"
    assert gateway.request("/auth/v1/user",token=invalid)[0] in {401,403}
    if secret is None:
        return
    payload = jwt_payload(tokens[0])
    now = int(time.time())
    fresh = signed_token({**payload,"iat":now-5,"exp":now+240},secret)
    if gateway.request("/auth/v1/user",token=fresh)[0] != 200:
        raise ValueError("The local gateway did not accept a fresh token signed with the rehearsal JWT secret.")
    expired = signed_token({**payload,"iat":now-480,"exp":now-240},secret)
    assert gateway.request("/auth/v1/user",token=expired)[0] in {401,403}


def resume_committed(conn,gateway,source):
    # Before rotating credentials, prove that this is the already committed fixture.
    users = conn.execute("select id,email from auth.users limit 3").fetchall()
    identities = {row["email"]:str(UUID(str(row["id"]))) for row in users}
    if len(users) != len(EMAILS) or identities.keys() != set(EMAILS):
        raise ValueError("Resume requires exactly the two original synthetic Auth accounts.")
    owners = tuple(identities[email] for email in EMAILS)
    snapshot = load_snapshot(source,dict(zip(("1","2"),owners)))
    report = migrate(conn,gateway.storage,snapshot,"verify")
    status,_ = gateway.request("/rest/v1/books?select=id",profile=True)
    if status not in {401,403}:
        raise ValueError(f"The anonymous link_notes probe did not return a permission denial (HTTP {status}).")
    tokens = tuple(gateway.renew_fixture_session(owner,email) for owner,email in zip(owners,EMAILS))
    print("Existing synthetic import verified. Continuing with fresh Auth-issued sessions.",flush=True)
    verify_http(gateway,snapshot,owners,tokens,None,allow_dashboard_pause=False)
    finish_scenario(conn,gateway.storage,snapshot,owners,report)
    return owners,tokens,report


def verify_hosted_expiry(gateway,token):
    expiry = jwt_payload(token)["exp"]
    if not isinstance(expiry,int) or expiry-time.time() > 3660:
        raise ValueError("Set the disposable project's access token expiry to an hour or less.")
    delay = max(0,expiry + 65 - time.time())
    print(f"HTTP Auth, account isolation, Storage and rollback passed. Waiting {int(delay)} seconds for JWT expiry.",flush=True)
    time.sleep(delay)
    if gateway.request("/auth/v1/user",token=token)[0] not in {401,403}:
        raise ValueError("Hosted Auth did not reject the expired access token.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosted-project-ref",help="Explicitly select the authorized disposable cloud project.")
    parser.add_argument("--check-config",action="store_true",help="Validate hosted configuration without connecting.")
    parser.add_argument("--resume-hosted",action="store_true",help="Continue a committed synthetic import after a failed HTTP checkpoint.")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run the rehearsal without Python optimization so all checks execute.")
    hosted = args.hosted_project_ref is not None
    if args.check_config and not hosted:
        parser.error("--check-config requires --hosted-project-ref.")
    if args.resume_hosted and (not hosted or args.check_config):
        parser.error("--resume-hosted requires --hosted-project-ref and cannot be used with --check-config.")
    if hosted:
        params,gateway = hosted_config(CONFIG,args.hosted_project_ref)
        if args.check_config:
            print("Hosted configuration passed offline validation.")
            return
        if not args.resume_hosted and not sys.stdin.isatty():
            parser.error("Use an interactive terminal for the hosted Data API setup checkpoint.")
        conn = psycopg.connect(autocommit=True,row_factory=dict_row,**params)
        secret = None
    else:
        storage = SupabaseStorage(os.environ["CLEO_SUPABASE_URL"],os.environ["CLEO_SUPABASE_SERVICE_KEY"])
        gateway = Gateway(storage,os.environ["CLEO_SUPABASE_PUBLIC_KEY"])
        secret = os.environ["CLEO_SUPABASE_JWT_SECRET"]
        conn = connect(os.environ["CLEO_MIGRATION_DSN"])
    with conn, tempfile.TemporaryDirectory(prefix="cleo-supabase-") as directory:
        source = Path(directory)/"synthetic.sqlite"
        create_fixture(source)
        if args.resume_hosted:
            owners,tokens,report = resume_committed(conn,gateway,source)
        else:
            owners,tokens,report = run_fresh(conn,gateway,source,secret)
        if hosted:
            verify_hosted_expiry(gateway,tokens[0])
        for owner in owners:
            if gateway.request("/auth/v1/admin/users/"+owner,"DELETE",admin=True)[0] not in {200,204}:
                raise ValueError("A synthetic Auth user remains in the disposable stack.")
        if conn.execute("select 1 from auth.users limit 1").fetchone():
            raise ValueError("A synthetic Auth user remains in the disposable stack.")
        print(json.dumps({"import":report,"final_state":"rolled_back"},sort_keys=True))
        print("Supabase HTTP Auth, PostgREST and Storage rehearsal passed.")


def run_fresh(conn,gateway,source,secret):
    if conn.execute("select 1 from auth.users limit 1").fetchone():
        raise ValueError("The disposable Supabase stack must start without Auth users.")
    if conn.execute("select to_regnamespace('link_notes') as existing").fetchone()["existing"]:
        raise ValueError("Use a fresh disposable Supabase database for the full rehearsal.")
    if secret is None:
        if (conn.execute("select to_regnamespace('cleo_migration') as existing").fetchone()["existing"]
            or conn.execute("select 1 from storage.buckets where id=%s",(BUCKET,)).fetchone()):
            raise ValueError("The hosted rehearsal journal and bucket must be absent at startup.")
        if gateway.request("/auth/v1/settings")[0] != 200:
            raise ValueError("The hosted publishable key could not read project Auth settings.")
        status,data = gateway.request("/auth/v1/admin/users?per_page=1",admin=True)
        if status != 200 or json.loads(data)["users"]:
            raise ValueError("The hosted secret key must have admin access to an empty Auth project.")
    owners,tokens = zip(*(gateway.enroll(email) for email in EMAILS))
    if secret is None:
        expiry = jwt_payload(tokens[0])["exp"]
        if not isinstance(expiry,int) or not 0 < expiry-time.time() <= 3660:
            raise ValueError("Set the disposable project's access token expiry to an hour or less.")
    snapshot = load_snapshot(source,dict(zip(("1","2"),owners)))
    report = scenario(conn,gateway.storage,snapshot,owners,
                      check_gateway=lambda:verify_http(gateway,snapshot,owners,tokens,secret))
    return owners,tokens,report


if __name__ == "__main__":
    try:
        main()
    except Exception as issue:
        # Service errors and assertions may include private values or credentials.
        message = str(issue) if isinstance(issue,ValueError) else type(issue).__name__
        raise SystemExit(f"Disposable Supabase rehearsal stopped: {message}") from None
