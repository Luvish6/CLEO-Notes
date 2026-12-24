"""Build synthetic fixtures only. This module never opens an existing user database."""
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMAILS = ("migration-one@example.test","migration-two@example.test")
IDS = ("33333333-3333-4333-8333-333333333331","33333333-3333-4333-8333-333333333332")
SCOPES = ("a"*32,"b"*32)
PDF = b"%PDF-1.4\nSynthetic migration fixture bytes\n%%EOF\n"
THUMBNAIL = b"\x89PNG\r\n\x1a\nSynthetic migration fixture bytes"


def create_fixture(filename):
    with Path(filename).open("xb"):
        pass
    with closing(sqlite3.connect(filename)) as conn, conn:
        conn.execute("pragma foreign_keys=on")
        for path in sorted((ROOT / "migrations").glob("[0-9][0-9][0-9].sql")):
            conn.executescript(path.read_text(encoding="utf-8"))
        conn.execute("pragma user_version=8")
        conn.executemany("insert into users(id,email,name,password,review_days) values(?,?,?,?,?)",[
            (1,EMAILS[0],"Synthetic One","fixture-only","2,4,12"),
            (2,EMAILS[1],"Synthetic Two","fixture-only","1,3,7"),
            (3,"migration-demo@demo.invalid","Synthetic Demo","fixture-only","1,3,7"),
        ])
        conn.execute("insert into sessions values('fixture-only',1,1796780000)")
        conn.execute("insert into ai_cache values(1,'fixture-only','{}',1796780000)")
        conn.executemany("insert into books(id,owner,title,description,color,travel_destination) values(?,?,?,?,?,?)",[
            (11,1,"Kyoto guide","Synthetic travel","blue","Kyoto"),
            (12,2,"Research","Synthetic sources","rose",""),
            (13,3,"Unmapped demo","","mint",""),
        ])
        conn.executemany("""insert into items(id,owner,book,kind,title,platform,content,provenance,
            summary,created,review_at,mime,attachment,thumbnail,thumbnail_mime,source_url)
            values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",[
            (21,1,11,"pdf","Field guide","PDF","Page source.","pdf text","Page source.",1796780000,1796866400,
             "application/pdf",PDF,None,None,None),
            (22,1,11,"note","Trip notes","Note","Visit Fushimi Inari Shrine.","note","Visit the shrine.",
             1796781111,1796869999,None,None,None,None,"https://example.test/kyoto"),
            (23,2,12,"link","Article","Web","Basalt forms from lava.","article","Article excerpt.",1796782222,1796872222,
             None,None,THUMBNAIL,"image/png","https://example.test/article"),
            (24,3,13,"note","Demo","Note","Demo only.","note","",1796782222,1796872222,None,None,None,None,None),
        ])
        conn.execute("insert into pdf_pages values(21,2,'Page source.')")
        conn.execute("insert into tasks(id,owner,title,due,done,priority) values(31,1,'Reserve tour','2027-01-05',0,'high')")
        conn.execute("insert into tasks(id,owner,title,due,done) values(32,2,'Read article','',1)")
        conn.execute("insert into study_progress values(11,1,'synthetic-card',3,2,4)")
        conn.execute("""insert into travel_suggestions values
             (41,11,22,'Fushimi Inari Shrine','fushimi inari shrine','attractions','Visit Fushimi Inari Shrine.','confirmed')""")
        conn.execute("""insert into travel_places(id,book,suggestion,name,category,notes,visited,rating,latitude,longitude,map_reference,coordinate_source)
            values(51,11,41,'Fushimi Inari Shrine','attractions','Bring water.',1,5,34.9671,135.7727,
            'https://www.openstreetmap.org/?mlat=34.9671&mlon=135.7727','confirmed_pin')""")
        conn.execute("insert into travel_stops values(11,51,1,0)")
        conn.executemany("insert into capture_scopes values(?,?)",[(1,SCOPES[0]),(2,SCOPES[1])])
        conn.executemany("insert into capture_receipts values(?,?,?,?,?)",[
            (1,"11111111-1111-4111-8111-111111111111","c"*64,22,0),
            (2,"22222222-2222-4222-8222-222222222222","d"*64,None,1),
        ])
