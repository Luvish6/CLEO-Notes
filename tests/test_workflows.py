import base64
import asyncio
import json
import os
import socket
import tempfile
import unittest
from io import BytesIO
from urllib.parse import urlsplit
from pathlib import Path
from unittest.mock import patch

from metadata import fetch_metadata, public_address


class Client:
    def __init__(self, application):
        self.application = application
        self.cookies = {}

    def call(self, path, payload=None, method=None, expected=200, headers=None):
        return asyncio.run(self.request(path, payload, method, expected, headers))

    async def request(self, path, payload, method, expected, headers):
        from http.cookies import SimpleCookie
        target = urlsplit(path)
        body = json.dumps(payload).encode() if payload is not None else b""
        cookie = "; ".join(f"{key}={value}" for key, value in self.cookies.items())
        request_headers = {"host": "localhost", "cookie": cookie, "content-type": "application/json",
                           "content-length": str(len(body)), **(headers or {})}
        scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"}, "scheme": "http",
                 "method": method or ("POST" if payload is not None else "GET"), "path": target.path,
                 "query_string": target.query.encode(), "root_path": "", "client": ("127.0.0.1", 0),
                 "server": ("localhost", 80), "http_version": "1.1",
                 "headers": [(k.lower().encode(), v.encode()) for k, v in request_headers.items()]}
        response_headers, chunks = [], []
        status = 0

        received = False

        async def receive():
            nonlocal received
            if received:
                await asyncio.Event().wait()
            received = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                response_headers.extend(message["headers"])
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))

        await self.application(scope, receive, send)
        content = b"".join(chunks)
        if status != expected:
            raise AssertionError((path, expected, status, content[:400]))
        for key, value in response_headers:
            if key == b"set-cookie":
                parsed = SimpleCookie(value.decode())
                for name, morsel in parsed.items():
                    self.cookies[name] = morsel.value
        if content and any(key == b"content-type" and value.startswith(b"application/json") for key, value in response_headers):
            return json.loads(content)
        return content


class Workflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        settings = patch.dict(os.environ, {"LINK_NOTES_DB": str(Path(temp.name) / "test.db"),
                                           "LINK_NOTES_METADATA": "1"})
        settings.start()
        cls.addClassCleanup(settings.stop)
        import app
        cls.application = app.app
        cls.backend = app

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        database = patch.object(self.backend, "DATABASE", Path(temp.name) / "isolated.db")
        database.start()
        self.addCleanup(database.stop)
        limit = patch.object(self.backend, "rate", self.backend.RateLimit())
        limit.start()
        self.addCleanup(limit.stop)
        self.backend.initialize()


    def test_capabilities_reveal_only_the_configured_answer_mode(self):
        client = Client(self.application)
        for provider, expected in [(None, "extractive"),
                                   (("ollama", "fixture-model", "http://127.0.0.1:11434/api/chat", ""), "ollama"),
                                   (("hosted", "fixture-model", "https://example.test/chat", "fixture-key"), "hosted")]:
            with self.subTest(mode=expected), patch.object(self.backend.ai, "provider", return_value=provider):
                result = client.call("/api/capabilities")
                self.assertEqual(set(result), {"pdf", "ocr", "answer_mode"})
                self.assertEqual(result["answer_mode"], expected)

    def test_production_signup_and_recovery_do_not_issue_app_sessions(self):
        client = Client(self.application)
        with patch.object(self.backend, "PUBLIC_ORIGIN", "https://cleo.example.test"), \
             patch.object(self.backend, "SUPABASE") as hosted:
            hosted.allow_request.return_value = True
            credentials = {"email":"reader@example.test","password":"synthetic-test-password"}
            self.assertEqual(client.call("/api/register", credentials, expected=201),
                             {"verification_required":True})
            hosted.signup.assert_called_once_with(credentials["email"], credentials["password"], "")
            client.call("/api/auth/recover", {"email":credentials["email"]}, expected=204)
            hosted.recover.assert_called_once_with(credentials["email"])
            token = "synthetic-token-hash-abcdef"
            client.call("/api/auth/reset", {"token_hash":token,"password":credentials["password"]},
                        headers={"origin":"https://elsewhere.example.test"}, expected=403)
            hosted.consume_email_token.assert_not_called()
            client.call("/api/auth/reset", {"token_hash":token,"password":credentials["password"]}, expected=204)
            hosted.consume_email_token.assert_called_once_with(token, "recovery", credentials["password"])
            client.call("/api/demo", method="POST", expected=404)
            self.assertFalse(client.cookies)

    def test_account_library_capture_and_isolation(self):
        a, b = Client(self.application), Client(self.application)
        a.call("/api/library", expected=401)
        credentials = {"email": "one@example.test", "password": "long-test-password", "name": "One"}
        a.call("/api/register", credentials, expected=201)
        b.call("/api/register", {**credentials, "email": "two@example.test"}, expected=201)
        book = a.call("/api/books", {"title": "Design"}, expected=201)["id"]
        b.call(f"/api/books/{book}", {"title": "Unowned"}, method="PUT", expected=404)
        b.call("/api/items", {"kind": "note", "book": book, "content": "No access."}, expected=404)
        item = a.call("/api/items", {"book": book, "url": "https://youtu.be/dQw4w9WgXcQ?si=test",
                      "content": "Use visible focus indicators. Test keyboard navigation."}, expected=201)["id"]
        duplicate = a.call("/api/items", {"url": "https://youtube.com/shorts/dQw4w9WgXcQ?utm_source=example"}, expected=201)
        self.assertEqual(duplicate, {"id": item, "duplicate": True})
        saved = a.call("/api/library")["items"][0]
        self.assertEqual(saved["provenance"], "caption")
        self.assertIn("visible focus", saved["summary"])
        self.assertEqual(saved["review_at"] - saved["created"], 86400)
        answer = a.call("/api/ask", {"question": "What about focus indicators?", "book": book})
        self.assertEqual(answer["citations"][0]["id"], item)
        self.assertFalse(b.call("/api/ask", {"question": "focus indicators"})["citations"])
        b.call(f"/api/items/{item}", {"state": "done"}, method="PATCH", expected=404)
        a.call(f"/api/items/{item}/review/dismiss", method="POST", expected=204)
        self.assertEqual(a.call("/api/library")["items"][0]["review_step"], 1)
        a.call(f"/api/books/{book}", method="DELETE", expected=204)
        self.assertIsNone(a.call("/api/library")["items"][0]["book"])
        a.call("/api/logout", method="POST", expected=204)
        a.call("/api/library", expected=401)
        a.call("/api/login", credentials)
        self.assertEqual(len(a.call("/api/library")["items"]), 1)
        a.call("/api/books", {"title": "Deletion cascade"}, expected=201)
        a.call("/api/account", method="DELETE", expected=204)
        a.call("/api/library", expected=401)

    def test_mutations_require_the_same_origin_scheme(self):
        client = Client(self.application)
        client.call("/api/demo", method="POST", expected=403, headers={"Origin":"https://localhost"})
        client.call("/api/demo", method="POST", expected=201, headers={"Origin":"http://localhost"})

    def test_upload_tasks_and_failed_metadata(self):
        client = Client(self.application)
        client.call("/api/demo", method="POST", expected=201)
        self.assertEqual(len(client.call("/api/library")["books"]), 4)
        client.call("/api/items", {"kind": "photo", "attachment": "YQ=="}, expected=422)
        png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNoD3P/DwAEsAIkGtzUYAAAAABJRU5ErkJggg=="
        item = client.call("/api/items", {"kind": "photo", "title": "Screenshot", "attachment": png}, expected=201)["id"]
        self.assertTrue(client.call(f"/api/items/{item}/attachment").startswith(b"\x89PNG\r\n\x1a\n"))
        client.call("/api/items", {"url": "file:///windows/system.ini"}, expected=422)
        client.call("/api/items", {"url": "http://127.0.0.1/?utm_source=test"}, expected=201)
        self.backend.metadata_worker(self.backend.db, self.backend.extractive)
        row = next(i for i in client.call("/api/library")["items"] if i["url"] == "http://127.0.0.1/")
        self.assertEqual(row["job"], "failed")
        self.assertEqual(row["summary"], "")
        client.call("/api/items", {"kind": "note", "content": "Cross site"}, expected=403,
                    headers={"Origin": "https://other.example"})
        task = client.call("/api/tasks", {"title": "Review notes", "due": "2026-12-15"}, expected=201)["id"]
        client.call(f"/api/tasks/{task}", {"title": "Review notes", "done": True}, method="PUT", expected=204)
        self.assertTrue(next(t for t in client.call("/api/library")["tasks"] if t["id"] == task)["done"])


    def test_photo_normalization_strips_metadata_and_preserves_private_deduplication(self):
        from PIL import Image, PngImagePlugin

        owner, other = Client(self.application), Client(self.application)
        for client in (owner, other):
            client.call("/api/demo", method="POST", expected=201)
        buffer = BytesIO()
        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", "Private fixture metadata")
        Image.new("RGBA",(2,3),(25,50,75,128)).save(buffer, format="PNG", pnginfo=info)
        raw = buffer.getvalue()
        payload = {"kind":"photo","attachment":base64.b64encode(raw).decode()}
        with patch.object(self.backend.documents, "normalize_image") as decoder:
            Client(self.application).call("/api/items",payload,expected=401)
            decoder.assert_not_called()
        item = owner.call("/api/items",payload,expected=201)["id"]
        clean = owner.call(f"/api/items/{item}/attachment")
        with Image.open(BytesIO(clean)) as image:
            self.assertEqual(image.size,(2,3))
            self.assertEqual(image.getpixel((0,0)),(25,50,75,128))
            self.assertNotIn("Comment", image.info)
        self.assertNotEqual(clean,raw)
        self.assertEqual(owner.call("/api/items",payload,expected=201),{"id":item,"duplicate":True})
        other.call(f"/api/items/{item}/attachment",expected=404)
        owner.call("/api/items",{"kind":"photo","attachment":base64.b64encode(raw[:36]).decode()},expected=422)
        oversized = BytesIO()
        Image.new("RGB",(4001,3000)).save(oversized,format="PNG")
        owner.call("/api/items",{"kind":"photo","attachment":base64.b64encode(oversized.getvalue()).decode()},expected=422)

    def test_rejected_origins_do_not_consume_login_quota(self):
        client = Client(self.application)
        credentials = {"email":"absent@example.test","password":"fixture-password"}
        for _ in range(9):
            client.call("/api/login",credentials,expected=403,headers={"origin":"https://example.test"})
        client.call("/api/login",credentials,expected=401)

    def test_upgrade_legacy_database_and_scoped_source_workflows(self):
        import sqlite3
        existing = Path(self.backend.DATABASE).with_name("legacy.db")
        with sqlite3.connect(existing) as conn:
            conn.executescript((self.backend.ROOT / "migrations/001.sql").read_text())
            conn.execute("INSERT INTO users VALUES(11,'old@example.test','Original','hash')")
            conn.execute("INSERT INTO books(id,owner,title,description,color) VALUES(12,11,'Legacy shelf','','blue')")
        with patch.object(self.backend,"DATABASE",existing):
            self.backend.initialize()
            self.backend.initialize()
            with self.backend.db() as conn:
                self.assertEqual(tuple(conn.execute("SELECT id,title,icon FROM books").fetchone()),(12,"Legacy shelf",""))
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],8)

        a,b = Client(self.application),Client(self.application)
        a.call("/api/demo",method="POST",expected=201)
        b.call("/api/demo",method="POST",expected=201)
        book = a.call("/api/books",{"title":"Hiking","icon":"travel"},expected=201)["id"]
        item = a.call("/api/items",{"url":"https://www.youtube.com/watch?v=dQw4w9WgXcQ","book":book},expected=201)["id"]
        b.call(f"/api/items/{item}/insights",method="POST",expected=404)
        b.call(f"/api/items/{item}/thumbnail",expected=404)
        b.call("/api/search",{"question":"hiking","book":book},expected=404)
        with patch("source_import.youtube_transcript",return_value=("authorized transcript","Prepare for the trail by 2027-01-05.","https://www.youtube.com/watch?v=dQw4w9WgXcQ","")) as importer:
            b.call(f"/api/items/{item}/import-source",{"token":"mock-token"},expected=404)
            importer.assert_not_called()
            a.call(f"/api/items/{item}/import-source",{"token":"mock-token"},expected=204)
        result=a.call(f"/api/items/{item}/insights",method="POST")
        self.assertEqual(result["source"]["type"],"authorized transcript")
        self.assertEqual(result["suggestions"][0]["due"],"2027-01-05")
        found=a.call("/api/search",{"question":"hiking","book":book})
        self.assertEqual(found["ids"],[item])
        answer=a.call("/api/ask",{"question":"What should I prepare for the trail?","book":book})
        self.assertEqual(answer["citations"][0]["excerpt"],"Prepare for the trail by 2027-01-05.")
        self.assertEqual(answer["mode"],"extractive")
        self.assertEqual(a.call(f"/api/books/{book}/brief")["total"],1)


    def test_pdf_upload_duplicate_isolation_and_page_citations(self):
        from pdf_fixture import sample_pdf
        a, b = Client(self.application), Client(self.application)
        for client in (a, b):
            client.call("/api/demo", method="POST", expected=201)
        if not a.call("/api/capabilities")["pdf"]:
            self.skipTest("Install pypdf for the document tests")
        payload = {"kind": "pdf", "title": "Field guide", "attachment": base64.b64encode(sample_pdf()).decode()}
        broken = base64.b64encode(b"%PDF-1.4 Invalid %%EOF").decode()
        a.call("/api/items", {**payload, "attachment": broken}, expected=422)
        saved = a.call("/api/items", payload, expected=201)
        self.assertFalse(saved["duplicate"])
        self.assertEqual(a.call("/api/items", payload, expected=201), {"id": saved["id"], "duplicate": True})
        self.assertNotEqual(b.call("/api/items", payload, expected=201)["id"], saved["id"])
        path = f"/api/items/{saved['id']}"
        b.call(path + "/attachment", expected=404)
        self.assertEqual(a.call(path + "/attachment"), sample_pdf())
        a.call(path, {"content": "Overwrite page evidence"}, method="PATCH", expected=422)
        answer = a.call("/api/ask", {"question": "How does basalt form?"})
        citation = next(c for c in answer["citations"] if c["id"] == saved["id"])
        self.assertEqual(citation["page"], 2)
        self.assertIn("cooling volcanic lava", citation["excerpt"])

    def test_screenshot_ocr_failure_cache_and_provenance(self):
        a, b = Client(self.application), Client(self.application)
        for client in (a, b):
            client.call("/api/demo", method="POST", expected=201)
        image = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNoD3P/DwAEsAIkGtzUYAAAAABJRU5ErkJggg=="
        identifier = a.call("/api/items", {"kind": "photo", "attachment": image, "content": "Manual source."}, expected=201)["id"]
        path = f"/api/items/{identifier}/ocr"
        b.call(path, method="POST", expected=404)
        with patch("documents.ocr_engine", return_value=None):
            a.call(path, method="POST", expected=409)
        with patch("documents.ocr_engine", return_value="local-tesseract"), patch("documents.read_screenshot", side_effect=ValueError("No readable text.")):
            a.call(path, method="POST", expected=422)
        with patch("documents.ocr_engine", return_value="local-tesseract"), patch("documents.read_screenshot", return_value="Unique visible text.") as engine:
            a.call(path, method="POST", expected=204)
            a.call(path, method="POST", expected=204)
            engine.assert_called_once()
        item = next(i for i in a.call("/api/library")["items"] if i["id"] == identifier)
        self.assertEqual(item["provenance"], "screenshot OCR and caption")
        self.assertIn("Manual source.", item["content"])
        self.assertIn("Unique visible text.", item["summary"])


    def test_study_uses_literal_evidence_and_records_private_progress(self):
        a, b = Client(self.application), Client(self.application)
        for client in (a, b):
            client.call("/api/demo", method="POST", expected=201)
        book = a.call("/api/books", {"title":"Geology"}, expected=201)["id"]
        text = "Basalt is formed by cooling volcanic lava. Quartz often appears in granite and sandstone."
        item = a.call("/api/items", {"kind":"note","book":book,"content":text}, expected=201)["id"]
        path = f"/api/books/{book}/study"
        b.call(path, expected=404)
        cards = a.call(path)["cards"]
        card = next(c for c in cards if c["options"])
        self.assertNotIn("answer", card)
        self.assertIn("____", card["prompt"])
        payload = {"question":card["id"],"mode":"flashcard"}
        b.call(path, payload, expected=404)
        revealed = a.call(path,payload)
        self.assertEqual(revealed["citation"]["id"],item)
        self.assertIn(revealed["citation"]["excerpt"],text)
        self.assertEqual(card["prompt"].replace("____",revealed["answer"]),revealed["citation"]["excerpt"])
        a.call(path,{**payload,"mode":"quiz","answer":"invented"},expected=422)
        graded = a.call(path,{**payload,"mode":"quiz","answer":revealed["answer"]})
        self.assertTrue(graded["correct"])
        self.assertEqual(graded["progress"],{"attempts":1,"correct":1,"reviews":1})
        saved = next(c for c in a.call(path)["cards"] if c["id"]==card["id"])
        self.assertEqual(saved["progress"]["correct"],1)


    def test_review_settings_priorities_and_inbox_suggestions(self):
        a, b = Client(self.application), Client(self.application)
        for client in (a,b):
            client.call("/api/demo",method="POST",expected=201)
        a.call("/api/settings/review",{"days":[2,2,12]},method="PUT",expected=422)
        a.call("/api/settings/review",{"days":[2,4,12]},method="PUT",expected=204)
        self.assertEqual(a.call("/api/library")["review_days"],[2,4,12])
        self.assertEqual(b.call("/api/library")["review_days"],[1,3,7])
        book = a.call("/api/books",{"title":"Volcanic Basalt Guide"},expected=201)["id"]
        item = a.call("/api/items",{"kind":"note","title":"Volcanic Basalt",
                                   "content":"Volcanic basalt guide."},expected=201)["id"]
        saved = next(row for row in a.call("/api/library")["items"] if row["id"]==item)
        self.assertEqual(saved["review_at"]-saved["created"],2*86400)
        a.call(f"/api/items/{item}/review/dismiss",method="POST",expected=204)
        after = next(row for row in a.call("/api/library")["items"] if row["id"]==item)
        self.assertEqual(after["review_at"]-saved["created"],4*86400)
        self.assertEqual(a.call("/api/inbox/suggestions")["suggestions"][str(item)]["id"],book)
        self.assertNotIn(str(item),b.call("/api/inbox/suggestions")["suggestions"])
        task = a.call("/api/tasks",{"title":"Confirm schedule","priority":"high"},expected=201)["id"]
        a.call(f"/api/tasks/{task}",{"title":"Confirm schedule","done":True},method="PUT",expected=204)
        self.assertEqual(next(row for row in a.call("/api/library")["tasks"] if row["id"]==task)["priority"],"high")


    def test_travel_book_suggestions_pins_and_itinerary(self):
        a, b = Client(self.application), Client(self.application)
        for client in (a,b):
            client.call("/api/demo",method="POST",expected=201)
        book = a.call("/api/books",{"title":"Spring route","travel_destination":"Kyoto, Japan"},expected=201)["id"]
        other = a.call("/api/books",{"title":"Other trip","travel_destination":"Osaka"},expected=201)["id"]
        a.call(f"/api/books/{book}",{"title":"Kyoto route"},method="PUT",expected=204)
        self.assertEqual(next(row for row in a.call("/api/library")["books"] if row["id"] == book)["travel_destination"],"Kyoto, Japan")
        base = f"/api/books/{book}/travel"
        b.call(base,expected=404)
        b.call(base+"/suggestions",method="POST",expected=404)
        note=a.call("/api/items",{"book":book,"kind":"note","title":"Ideas","content":"Visit Fushimi Inari Shrine. Stay at Kyoto Hotel."},expected=201)["id"]
        article=a.call("/api/items",{"book":book,"kind":"link","url":"https://example.test/trip",
                                   "content":"Explore Nishiki Market."},expected=201)["id"]
        a.call(base+"/suggestions",method="POST")
        data=a.call(base)
        temple=next(row for row in data["suggestions"] if row["name"]=="Fushimi Inari Shrine")
        hotel=next(row for row in data["suggestions"] if row["name"]=="Kyoto Hotel")
        market=next(row for row in data["suggestions"] if row["name"]=="Nishiki Market")
        self.assertEqual((temple["item"],temple["excerpt"]),(note,"Visit Fushimi Inari Shrine."))
        self.assertEqual((market["item"],market["source_url"]),(article,"https://example.test/trip"))
        a.call(base+f"/suggestions/{hotel['id']}/reject",method="POST",expected=204)
        self.assertEqual(a.call(base+"/suggestions",method="POST")["added"],0)
        marker="https://www.openstreetmap.org/?mlat=34.9671&mlon=135.7727#map=17/34.9671/135.7727"
        payload={"name":"Fushimi Inari","category":"attractions","suggestion":temple["id"],"map_reference":marker}
        a.call(base+"/places",payload,expected=422)
        b.call(base+"/places",{**payload,"confirm_pin":True},expected=404)
        first=a.call(base+"/places",{**payload,"confirm_pin":True},expected=201)["id"]
        second=a.call(base+"/places",{"name":"Station","category":"transport"},expected=201)["id"]
        outside=a.call(f"/api/books/{other}/travel/places",{"name":"Outside","category":"hotels"},expected=201)["id"]
        state=a.call(base)
        attached=next(place for place in state["places"] if place["id"]==first)
        self.assertEqual((attached["coordinate_source"], attached["latitude"], attached["item"]),("confirmed_pin",34.9671,note))
        self.assertIsNone(next(p for p in state["places"] if p["id"]==second)["latitude"])
        a.call(base+f"/places/{first}",{"name":"Fushimi Inari","category":"attractions","visited":True,"rating":5,
                                      "map_reference":attached["map_reference"]},method="PUT",expected=204)
        edited = next(p for p in a.call(base)["places"] if p["id"]==first)
        self.assertEqual((edited["visited"],edited["rating"]),(1,5))
        itinerary=base+"/itinerary"
        a.call(itinerary,{"revision":state["revision"],"days":[{"day":1,"places":[outside]}]},method="PUT",expected=422)
        a.call(itinerary,{"revision":state["revision"],"days":[{"day":1,"places":[second,first]},{"day":2,"places":[first]}]},method="PUT",expected=204)
        a.call(itinerary,{"revision":state["revision"],"days":[]},method="PUT",expected=409)
        self.assertEqual(a.call(base)["days"],[{"day":1,"places":[second,first]},{"day":2,"places":[first]}])
        a.call(f"/api/items/{note}",method="DELETE",expected=204)
        self.assertIsNone(next(p for p in a.call(base)["places"] if p["id"]==first)["item"])
        a.call(base+f"/places/{first}",method="DELETE",expected=204)
        self.assertEqual(a.call(base)["days"],[{"day":1,"places":[second]}])
        a.call(f"/api/books/{book}",method="DELETE",expected=204)
        a.call(base,expected=404)


    def test_offline_receipts_replay_and_account_isolation(self):
        from uuid import uuid4
        a, b = Client(self.application), Client(self.application)
        for client in (a,b):
            client.call("/api/demo",method="POST",expected=201)
        scope = a.call("/api/capture-context")["scope"]
        self.assertNotEqual(scope,b.call("/api/capture-context")["scope"])
        note = {"kind":"note","content":"Private selected text","url":"https://example.test/snippet",
                "capture_id":str(uuid4()),"capture_scope":scope}
        b.call("/api/items",note,expected=403)
        first = a.call("/api/items",note,expected=201)
        replay = a.call("/api/items",note,expected=201)
        self.assertEqual(replay,{"id":first["id"],"duplicate":False,"replayed":True})
        row = next(row for row in a.call("/api/library")["items"] if row["id"]==first["id"])
        self.assertEqual(row["source_url"],note["url"])
        a.call("/api/items",{**note,"content":"Different content"},expected=409)
        a.call(f"/api/items/{first['id']}",method="DELETE",expected=204)
        self.assertIsNone(a.call("/api/items",note,expected=201)["id"])
        self.assertFalse(any(row["content"]==note["content"] for row in b.call("/api/library")["items"]))

    def test_duplicate_offline_url_does_not_discard_new_text(self):
        from uuid import uuid4
        client = Client(self.application)
        client.call("/api/demo",method="POST",expected=201)
        scope = client.call("/api/capture-context")["scope"]
        url = "https://example.test/source"
        client.call("/api/items",{"kind":"link","url":url},expected=201)
        note = {"kind":"link","url":url,"content":"Keep this excerpt","capture_scope":scope,"capture_id":str(uuid4())}
        client.call("/api/items",note,expected=409)
        recovered = client.call("/api/items",{**note,"kind":"note"},expected=201)
        item = next(row for row in client.call("/api/library")["items"] if row["id"]==recovered["id"])
        self.assertEqual((item["kind"],item["content"],item["source_url"]),("note","Keep this excerpt",url))


    def test_invalid_and_expired_sessions_cannot_read_or_sync_captures(self):
        from uuid import uuid4
        client = Client(self.application)
        client.call("/api/demo",method="POST",expected=201)
        scope = client.call("/api/capture-context")["scope"]
        token = client.cookies[self.backend.COOKIE]
        payload = {"kind":"note","title":"Offline fixture","content":"Keep queued",
                   "capture_scope":scope,"capture_id":str(uuid4())}
        client.cookies[self.backend.COOKIE] = "invalid-local-test-token"
        client.call("/api/capture-context",expected=401)
        client.call("/api/items",payload,expected=401)
        client.cookies[self.backend.COOKIE] = token
        with self.backend.db() as conn:
            conn.execute("UPDATE sessions SET expires=0 WHERE token=?",(self.backend.digest(token),))
        client.call("/api/library",expected=401)
        client.call("/api/items",payload,expected=401)


class MetadataTests(unittest.TestCase):
    def test_rejects_non_public_dns_records(self):
        def record(address):
            return (socket.AF_INET, socket.SOCK_STREAM, 0, "", (address, 443))
        with patch("metadata.socket.getaddrinfo", return_value=[record("8.8.8.8"), record("127.0.0.1")]):
            with self.assertRaises(ValueError):
                public_address("example.test")

    def test_parses_permitted_public_metadata_and_honors_robots(self):
        with patch("metadata.public_address", return_value="8.8.8.8"), patch("metadata.read") as read:
            read.side_effect = ["User-agent: *\nDisallow: /private", "<title>A title</title><meta name='description' content='A description.'>"]
            self.assertEqual(fetch_metadata("https://example.test/read"), ("A title", "A description."))
            read.reset_mock()
            read.side_effect = ["User-agent: *\nDisallow: /"]
            with self.assertRaises(ValueError):
                fetch_metadata("https://example.test/read")
            self.assertEqual(read.call_count, 1)


if __name__ == "__main__":
    unittest.main()
