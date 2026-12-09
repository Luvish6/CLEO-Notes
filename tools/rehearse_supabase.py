"""Run the full HTTP rehearsal against an already-running, empty local Supabase stack."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request

from migrate_sqlite import BUCKET, SupabaseStorage, connect, load_snapshot
from migration_fixture import EMAILS, create_fixture
from rehearse_postgres import scenario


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
        key = self.storage.key if admin else self.public_key
        headers = {"apikey":key}
        if admin or token:
            headers["Authorization"] = "Bearer " + (key if admin else token)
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
            raise ValueError(f"Local synthetic user enrollment failed (HTTP {status}).")
        identity = json.loads(data)
        owner = (identity.get("user") or identity)["id"]
        status,data = self.request("/auth/v1/token?grant_type=password","POST",{"email":email,"password":password})
        if status != 200:
            raise ValueError(f"Local synthetic sign-in failed (HTTP {status}).")
        return owner,json.loads(data)["access_token"]


def verify_http(gateway,snapshot,tokens,secret):
    books = "/rest/v1/books?select=id"
    assert gateway.request(books,profile=True)[0] in {401,403}
    for token,expected in zip(tokens,(11,12)):
        status,data = gateway.request(books,token=token,profile=True)
        assert status==200 and json.loads(data)==[{"id":expected}]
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
    part = tokens[0].split(".")[1]
    payload = json.loads(base64.urlsafe_b64decode(part+"="*(-len(part)%4)))
    now = int(time.time())
    fresh = signed_token({**payload,"iat":now-5,"exp":now+240},secret)
    if gateway.request("/auth/v1/user",token=fresh)[0] != 200:
        raise ValueError("The local gateway did not accept a fresh token signed with the rehearsal JWT secret.")
    expired = signed_token({**payload,"iat":now-480,"exp":now-240},secret)
    assert gateway.request("/auth/v1/user",token=expired)[0] in {401,403}


def main():
    storage = SupabaseStorage(os.environ["CLEO_SUPABASE_URL"],os.environ["CLEO_SUPABASE_SERVICE_KEY"])
    gateway = Gateway(storage,os.environ["CLEO_SUPABASE_PUBLIC_KEY"])
    secret = os.environ["CLEO_SUPABASE_JWT_SECRET"]
    with connect(os.environ["CLEO_MIGRATION_DSN"]) as conn, tempfile.TemporaryDirectory(prefix="cleo-supabase-") as directory:
        if conn.execute("select 1 from auth.users limit 1").fetchone():
            raise ValueError("The disposable Supabase stack must start without Auth users.")
        if conn.execute("select to_regnamespace('link_notes') as existing").fetchone()["existing"]:
            raise ValueError("Use a fresh disposable Supabase database for the full rehearsal.")
        owners,tokens = zip(*(gateway.enroll(email) for email in EMAILS))
        source = Path(directory)/"synthetic.sqlite"
        create_fixture(source)
        snapshot = load_snapshot(source,dict(zip(("1","2"),owners)))
        report = scenario(conn,storage,snapshot,owners,check_gateway=lambda:verify_http(gateway,snapshot,tokens,secret))
        for owner in owners:
            if gateway.request("/auth/v1/admin/users/"+owner,"DELETE",admin=True)[0] not in {200,204}:
                raise ValueError("A synthetic Auth user remains in the disposable stack.")
        print(json.dumps({"import":report,"final_state":"rolled_back"},sort_keys=True))
        print("Local Supabase HTTP Auth, PostgREST and Storage rehearsal passed.")


if __name__ == "__main__":
    try:
        main()
    except Exception as issue:
        # Service errors and assertions may include private values or credentials.
        message = str(issue) if isinstance(issue,ValueError) else type(issue).__name__
        raise SystemExit(f"Disposable Supabase rehearsal stopped: {message}") from None
