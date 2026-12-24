"""Run synthetic SQLite checks against the exact local release image."""
import base64
import hashlib
import http.client
import json
import os
import secrets
import sqlite3
import ssl
import statistics
import subprocess
import sys
import tempfile
import time
from contextlib import closing, contextmanager
from http.cookies import SimpleCookie
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = "/srv/link-notes/data"
sys.path.insert(0, str(ROOT / "tests"))
from pdf_fixture import sample_pdf


def docker(*args, check=True):
    return subprocess.run(["docker", *args], check=check, capture_output=True, text=True).stdout.strip()


class Client:
    def __init__(self, port, tls=None, cookies=None):
        self.port, self.tls = port, tls
        self.cookies = dict(cookies or {})

    @property
    def origin(self):
        scheme = "https" if self.tls else "http"
        return f"{scheme}://127.0.0.1:{self.port}"

    def connection(self, timeout=10):
        if self.tls:
            return http.client.HTTPSConnection("127.0.0.1", self.port, context=self.tls, timeout=timeout)
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)

    def call(self, method, path, expected=200, payload=None, extra=None):
        headers = {"Cookie": "; ".join(f"{k}={v}" for k,v in self.cookies.items()), **(extra or {})}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload)
        with closing(self.connection()) as conn:
            conn.request(method,path,body,headers)
            response = conn.getresponse()
            data = response.read()
            assert response.status == expected, f"{method} {path}: expected {expected}, got {response.status}"
            for value in response.headers.get_all("Set-Cookie", []):
                self.cookies.update({key: morsel.value for key,morsel in SimpleCookie(value).items()})
            return response.headers, data


def ready(name, tls, start):
    endpoint = docker("port",name,"8000/tcp")
    assert endpoint.startswith("127.0.0.1:") and "\n" not in endpoint, "Port must bind only to loopback"
    client = Client(int(endpoint.split(":")[1]),tls)
    for _ in range(250):
        try:
            client.call("GET","/api/capabilities")
            print(f"Startup to readiness, {name.rsplit('-',1)[1]}: {time.perf_counter()-start:.2f}s")
            return client
        except (OSError,http.client.HTTPException):
            time.sleep(.1)
    raise AssertionError("Container did not become ready")


@contextmanager
def container(image, name, *, certs=None, restored=None):
    args = ["run","-d","--name",name,"-p","127.0.0.1::8000",
            "--read-only","--cap-drop=ALL","--security-opt","no-new-privileges=true",
            "--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
            "-e","LINK_NOTES_BACKEND=sqlite"]
    command = []
    tls = None
    if certs:
        args += ["-e","LINK_NOTES_SECURE_COOKIE=1","--mount",f"type=bind,source={certs},target=/certs,readonly"]
        command = ["python","-m","uvicorn","app:app","--host","0.0.0.0","--port","8000","--no-proxy-headers",
                   "--ssl-keyfile","/certs/key.pem","--ssl-certfile","/certs/cert.pem"]
        tls = ssl.create_default_context(cafile=str(certs/"cert.pem"))
    if restored:
        args += ["--mount",f"type=bind,source={restored},target={DATA_PATH}",
                 "-e",f"LINK_NOTES_DB={DATA_PATH}/restored.sqlite3"]
    else:
        args += ["--volume", DATA_PATH]
    start = time.perf_counter()
    docker(*args,image,*command)
    try:
        client = ready(name,tls,start)
        status = docker("exec",name,"cat","/proc/1/status")
        fields = dict(line.split(":",1) for line in status.splitlines() if ":" in line)
        assert fields["Uid"].split() == ["10001"] * 4
        assert int(fields["CapEff"].strip(),16) == int(fields["CapBnd"].strip(),16) == 0
        assert fields["NoNewPrivs"].strip() == "1"
        assert docker("inspect","-f","{{.HostConfig.ReadonlyRootfs}}",name) == "true"
        docker("exec",name,"sh","-ec",f'test -w /tmp && test -w {DATA_PATH} && test ! -w /srv/link-notes')
        yield client
    finally:
        docker("rm","--force","--volumes",name,check=False)


def exercise(client, pdf):
    other = Client(client.port,client.tls)
    client.call("GET","/api/library",401)
    root,_ = client.call("GET","/",307)
    assert root["Location"] == "/preview/"
    assert b"/preview/_next/" in client.call("GET","/preview/")[1]
    assert b"/static/app.js" in client.call("GET","/classic/")[1]

    accounts = []
    for index, http in enumerate((client,other),1):
        login = {"email":f"release-fixture-{index}@example.test","password":secrets.token_urlsafe(18)}
        headers,_ = http.call("POST","/api/register",201,login,{"Origin":http.origin})
        cookies = SimpleCookie()
        for value in headers.get_all("Set-Cookie",[]):
            cookies.load(value)
        session = cookies["link_notes_session"]
        assert session["secure"] and session["httponly"] and session["samesite"].lower() == "strict"
        accounts.append(login)
    client.call("POST","/api/logout",204)
    client.call("GET","/api/library",401)
    client.call("POST","/api/login",200,accounts[0])
    item = json.loads(client.call("POST","/api/items",201,{"kind":"pdf","title":"Synthetic release PDF",
                    "attachment":base64.b64encode(pdf).decode()})[1])["id"]
    attachment = f"/api/items/{item}/attachment"
    headers, bytes_received = client.call("GET",attachment)
    assert bytes_received == pdf and "attachment" in headers["Content-Disposition"]
    other.call("GET",attachment,404)
    Client(client.port,client.tls).call("GET",attachment,401)

    scope = json.loads(client.call("GET","/api/capture-context")[1])["scope"]
    capture = {"kind":"note","content":"Synthetic offline note","capture_scope":scope,
               "capture_id":"b37c10b9-7e9d-442d-b715-f3fd8cdccdb7"}
    other.call("POST","/api/items",403,capture)
    saved = json.loads(client.call("POST","/api/items",201,capture)[1])
    replay = json.loads(client.call("POST","/api/items",201,capture)[1])
    assert replay["id"] == saved["id"] and replay["replayed"]

    client.call("GET","/api/library",400,extra={"Host":"unknown.example.test"})
    client.call("POST","/api/logout",403,extra={"Origin":client.origin.replace("https:", "http:")})
    with closing(client.connection()) as conn:
        conn.putrequest("POST","/api/items")
        conn.putheader("Content-Length","7100001")
        conn.endheaders()
        response = conn.getresponse()
        assert response.status == 413
        response.read()
    with closing(client.connection()) as conn:
        conn.request("POST","/api/items",body=[b"{}"],encode_chunked=True)
        response = conn.getresponse()
        assert response.status == 411
        response.read()
    for i in range(8):
        credentials = {"email":"absent@example.test","password":"synthetic-password"}
        client.call("POST","/api/login",401 if i < 7 else 429,credentials,
                    {"X-Forwarded-For":f"192.0.2.{i+1}"})
    times = []
    for _ in range(9):
        start = time.perf_counter()
        client.call("GET","/api/library")
        times.append((time.perf_counter()-start)*1000)
    print(f"Authenticated library latency (9 HTTPS requests): median {statistics.median(times):.1f} ms; max {max(times):.1f} ms")
    print("Passed HTTPS, secure cookies, trusted Host, origin, size limits, rate limit, React/Classic routing, authentication, private PDF and offline replay.")
    return attachment


def copy_database(source, destination):
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(destination)) as dst:
        src.backup(dst)


def inspect_database(path):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as conn:
        assert conn.execute("pragma integrity_check").fetchall() == [("ok",)]
        assert not conn.execute("pragma foreign_key_check").fetchall()
        tables = conn.execute("select name from sqlite_master where type='table' order by name").fetchall()
        counts = {name:conn.execute(f'select count(*) from "{name}"').fetchone()[0] for name, in tables}
        hashes = [hashlib.sha256(blob).hexdigest() for blob, in conn.execute("select attachment from items where attachment is not null order by id")]
        return counts,hashes


def main(image):
    pdf = sample_pdf()
    label = "cleo-verification-" + secrets.token_hex(6)
    with tempfile.TemporaryDirectory(prefix="cleo-image-") as directory:
        work = Path(directory)
        certs = work/"certs"
        certs.mkdir()
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=localhost",
                        "-addext","subjectAltName=IP:127.0.0.1,DNS:localhost","-keyout",str(certs/"key.pem"),
                        "-out",str(certs/"cert.pem")],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
        (certs/"key.pem").chmod(0o644)
        source_name = label+"-https"
        with container(image,source_name,certs=certs) as client:
            attachment = exercise(client,pdf)
            print("Memory after smoke: "+docker("stats","--no-stream","--format","{{.MemUsage}}",source_name))
            docker("stop",source_name)
            source, backup = work/"source.sqlite3",work/"backup.sqlite3"
            docker("cp",source_name+f":{DATA_PATH}/link-notes.sqlite3",str(source))
            restored = work/"restore"
            restored.mkdir(mode=0o777)
            restored.chmod(0o777)
            restored_db = restored/"restored.sqlite3"
            copy_database(source,backup)
            copy_database(backup,restored_db)
            restored_db.chmod(0o666)
            assert inspect_database(source) == inspect_database(backup) == inspect_database(restored_db)
            assert inspect_database(restored_db)[1] == [hashlib.sha256(pdf).hexdigest()]

            def original():
                start = time.perf_counter()
                docker("start",source_name)
                current = ready(source_name,client.tls,start)
                current.cookies = client.cookies.copy()
                return current

            marker = "Created after the backup"
            original().call("POST","/api/books",201,{"title":marker})
            docker("stop",source_name)
            with container(image,label+"-restore",certs=certs,restored=restored) as recovered:
                recovered.cookies = client.cookies.copy()
                assert recovered.call("GET",attachment)[1] == pdf
                assert marker not in recovered.call("GET","/api/library")[1].decode()
            assert marker in original().call("GET","/api/library")[1].decode()
        print("Passed SQLite backup, restore, integrity, foreign keys, attachment hash and rollback to the unchanged source database.")

        fixture = work/"field-guide.pdf"
        fixture.write_bytes(pdf)
        with container(image,label+"-browser") as client:
            env = {**os.environ,"LINK_NOTES_TEST_URL":client.origin,"LINK_NOTES_TEST_PREVIEW":"1",
                   "CLEO_TEST_PDF_FIXTURE":str(fixture),"LINK_NOTES_BROWSER_TIMEOUT_MS":"15000"}
            subprocess.run(["node","tests/browser.cjs"],cwd=ROOT,env=env,check=True)


if __name__ == "__main__":
    main(sys.argv[1])
