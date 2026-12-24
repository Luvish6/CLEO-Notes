"""Rehearse against an ephemeral native PostgreSQL cluster with synthetic data."""
import argparse
import secrets
import socket
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo

from migrate_sqlite import ROOT, connect, load_snapshot, migrate, sha
from migration_fixture import EMAILS, IDS, PDF, SCOPES, create_fixture


@contextmanager
def cluster(binaries,root):
    def executable(name):
        plain = binaries / name
        return str(plain if plain.exists() else plain.with_suffix(".exe"))

    data = root / "cluster"
    password_file = root / "bootstrap-password"
    password = secrets.token_urlsafe(24)
    password_file.write_text(password,encoding="ascii")
    with (root / "postgres.log").open("wb") as log:
        subprocess.run([executable("initdb"),"-D",str(data),"-U","postgres","--auth-local=trust",
                        "--auth-host=scram-sha-256","--encoding=UTF8","--no-locale","--pwfile="+str(password_file)],
                       stdout=log,stderr=subprocess.STDOUT,check=True,timeout=50)
    password_file.unlink()
    with socket.socket() as port_probe:
        port_probe.bind(("127.0.0.1",0))
        port = port_probe.getsockname()[1]
    control = executable("pg_ctl")
    try:
        subprocess.run([control,"-D",str(data),"-l",str(root/"postgres.log"),"-o",
                       f"-h 127.0.0.1 -p {port}", "-w","-t","25","start"],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=35)
        yield make_conninfo(host="127.0.0.1",port=port,user="postgres",password=password,dbname="postgres")
    except subprocess.CalledProcessError:
        tail = (root/"postgres.log").read_text(encoding="utf-8",errors="replace").splitlines()[-6:]
        print("\n".join(tail))
        raise
    finally:
        if (data/"postmaster.pid").exists():
            subprocess.run([control,"-D",str(data),"-m","fast","-w","stop"],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=30)


class FixtureStorage:
    """Store synthetic bytes in the RLS-backed SQL fixture, never in hosted Storage."""
    def __init__(self,conn):
        self.conn = conn

    def get(self,key):
        row = self.conn.execute("select data from storage.objects where bucket_id='link-notes-private' and name=%s",(key,)).fetchone()
        return bytes(row["data"]) if row else None

    def put(self,obj):
        self.conn.execute("insert into storage.objects values('link-notes-private',%s,%s,%s)",(obj.key,obj.data,obj.mime))

    def delete(self,key):
        self.conn.execute("delete from storage.objects where bucket_id='link-notes-private' and name=%s",(key,))


def must_fail(action,error=ValueError):
    try:
        action()
    except error:
        return
    raise AssertionError("Expected operation to fail")


@contextmanager
def as_user(conn,role,owner=""):
    assert role in {"anon","authenticated"}
    with conn.transaction(force_rollback=True):
        conn.execute("set local role "+role)
        conn.execute("select set_config('request.jwt.claim.sub',%s,true)",(str(owner),))
        yield


def check_rls(conn,owners,snapshot,fixture_objects=False):
    with as_user(conn,"anon"):
        with conn.transaction():
            assert conn.execute("select auth.uid() as id").fetchone()["id"] is None
        if fixture_objects:
            assert not conn.execute("select name from storage.objects").fetchall()
        must_fail(lambda: conn.execute("select * from link_notes.books"), psycopg.errors.InsufficientPrivilege)
    with as_user(conn,"authenticated",""):
        assert not conn.execute("select id from link_notes.books").fetchall()
        assert not conn.execute("select link_notes.capture_scope_matches(%s) as allowed",(SCOPES[0],)).fetchone()["allowed"]
    with as_user(conn,"authenticated",owners[0]):
        assert [row["id"] for row in conn.execute("select id from link_notes.books")] == [11]
        assert conn.execute("update link_notes.items set title='Cross account' where id=23").rowcount == 0
        assert conn.execute("delete from link_notes.tasks where id=32").rowcount == 0
        assert conn.execute("select link_notes.capture_scope_matches(%s) as allowed",(SCOPES[0],)).fetchone()["allowed"]
        assert not conn.execute("select link_notes.capture_scope_matches(%s) as allowed",(SCOPES[1],)).fetchone()["allowed"]
        if fixture_objects:
            assert [bytes(row["data"]) for row in conn.execute("select data from storage.objects")] == [PDF]
            assert conn.execute("delete from storage.objects where name=%s",(snapshot.objects[-1].key,)).rowcount == 0
            bucket = conn.execute("select count(*) as n from storage.objects").fetchone()
            assert bucket["n"] == 1
        must_fail(lambda: conn.execute("update link_notes.items set book=12 where id=21"),psycopg.errors.ForeignKeyViolation)
    with as_user(conn,"authenticated",owners[1]):
        assert [row["id"] for row in conn.execute("select id from link_notes.books")] == [12]
        assert not conn.execute("select * from link_notes.pdf_pages").fetchall()
        assert not conn.execute("select * from link_notes.travel_stops").fetchall()
        assert not conn.execute("select * from link_notes.study_progress").fetchall()
        if fixture_objects:
            assert conn.execute("select data from storage.objects where name=%s",(snapshot.objects[0].key,)).fetchone() is None
        must_fail(lambda: conn.execute("select * from link_notes.capture_receipts"),psycopg.errors.InsufficientPrivilege)
    with as_user(conn,"authenticated",owners[1]):
        if fixture_objects:
            must_fail(lambda: conn.execute("insert into storage.objects values('link-notes-private',%s,%s,'application/pdf')",
                                           (str(owners[0])+"/foreign.pdf",PDF)),psycopg.errors.InsufficientPrivilege)
    with as_user(conn,"authenticated",owners[1]):
        must_fail(lambda: conn.execute("update link_notes.books set owner=%s where id=12",(owners[0],)),
                  psycopg.errors.InsufficientPrivilege)
    with conn.transaction(force_rollback=True):
        must_fail(lambda: conn.execute("update link_notes.capture_receipts set item=21 where owner=%s",(owners[1],)),
                  psycopg.errors.ForeignKeyViolation)
    if fixture_objects:
        with conn.transaction(force_rollback=True):
            conn.execute("delete from auth.users where id=%s",(owners[0],))
            with as_user(conn,"authenticated",owners[0]):
                assert not conn.execute("select data from storage.objects").fetchall()


def scenario(conn,storage,snapshot,owners,fixture_objects=False,check_gateway=None):
    class Interrupted:
        def get(self,key):
            return storage.get(key)

        def put(self,obj):
            storage.put(obj)
            raise ValueError("Synthetic interruption after Storage commit.")

    must_fail(lambda: migrate(conn,storage,snapshot,"verify"))
    assert conn.execute("select to_regnamespace('cleo_migration') as namespace").fetchone()["namespace"] is None
    must_fail(lambda: migrate(conn,Interrupted(),snapshot,"import"))
    assert conn.execute("select count(*) as n from link_notes.books").fetchone()["n"] == 0
    report = migrate(conn,storage,snapshot,"import")
    assert report["verified_files"] == 2 and report["counts"]["books"] == 2
    assert report == migrate(conn,storage,snapshot,"import") == migrate(conn,storage,snapshot,"verify")
    assert conn.execute("select extract(epoch from created)::bigint as stamp from link_notes.items where id=21").fetchone()["stamp"] == 1796780000
    assert conn.execute("select item from link_notes.capture_receipts where duplicate").fetchone()["item"] is None
    with conn.transaction(force_rollback=True):
        identifier = conn.execute("insert into link_notes.books(owner,title) values(%s,'Identity probe') returning id",(owners[0],)).fetchone()["id"]
        assert identifier > 12
    check_rls(conn,owners,snapshot,fixture_objects)
    if check_gateway:
        check_gateway()
    finish_scenario(conn,storage,snapshot,owners,report)
    return report


def finish_scenario(conn,storage,snapshot,owners,report):
    conn.execute("update link_notes.books set title='Changed after cutover' where id=11")
    must_fail(lambda: migrate(conn,storage,snapshot,"rollback"))
    conn.execute("update link_notes.books set title='Kyoto guide' where id=11")
    assert migrate(conn,storage,snapshot,"rollback")["state"]=="rolled_back"
    assert migrate(conn,storage,snapshot,"rollback")["state"]=="rolled_back"
    assert all(storage.get(obj.key) is None for obj in snapshot.objects)
    assert conn.execute("select count(*) as n from auth.users").fetchone()["n"]==2

    broken = replace(snapshot, fingerprint=sha(b"synthetic-conflicting-source"))
    broken.rows = {**snapshot.rows,"travel_stops":[{**snapshot.rows["travel_stops"][0],"owner":owners[1]}]}
    must_fail(lambda: migrate(conn,storage,broken,"import"),psycopg.errors.ForeignKeyViolation)
    assert conn.execute("select count(*) as n from link_notes.books").fetchone()["n"] == 0
    assert migrate(conn,storage,broken,"rollback")["state"]=="rolled_back"
    assert report == migrate(conn,storage,snapshot,"import")
    assert migrate(conn,storage,snapshot,"rollback")["state"]=="rolled_back"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--postgres-bin",type=Path,required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="cleo-postgres-") as directory:
        root = Path(directory)
        source = root/"synthetic.sqlite"
        create_fixture(source)
        snapshot = load_snapshot(source,{"1":IDS[0],"2":IDS[1]})
        with cluster(args.postgres_bin.resolve(),root) as dsn, connect(dsn) as conn:
            conn.execute((ROOT/"tools/postgres_fixture.sql").read_text(encoding="utf-8"))
            for owner,email in zip(IDS,EMAILS):
                conn.execute("insert into auth.users values(%s,%s,now())",(owner,email))
            report = scenario(conn,FixtureStorage(conn),snapshot,IDS,fixture_objects=True)
            print(conn.execute("show server_version").fetchone()["server_version"])
            print({"import":report,"final_state":"rolled_back"})
            print("Native PostgreSQL RLS and fixture object policies passed; Auth and Storage HTTP services were not used.")


if __name__ == "__main__":
    main()
