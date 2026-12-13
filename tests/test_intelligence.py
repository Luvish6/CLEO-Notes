import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch

import intelligence as ai
import metadata
import source_import


class IntelligenceTests(unittest.TestCase):
    @contextmanager
    def database(self):
        yield self.conn

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript("""CREATE TABLE users(id integer primary key);
            INSERT INTO users VALUES(1),(2);
            CREATE TABLE ai_cache(owner integer,cache_key text,payload text,created integer,
            PRIMARY KEY(owner,cache_key));""")

    def test_meaning_search_and_cache_owner_boundary(self):
        note = {"id":3,"title":"Trail packing","content":"Pack water for the trail.","tags":""}
        unrelated = {"id":2,"title":"Scissors","content":"Paper and tape.","tags":""}
        with patch.dict(os.environ, {"LINK_NOTES_AI_PROVIDER":""}):
            self.assertEqual(ai.rank(self.database,1,"hiking",[unrelated,note]),[note])
        self.assertEqual(ai.cached(self.database,1,["same"],lambda:"one"),"one")
        self.assertEqual(ai.cached(self.database,2,["same"],lambda:"two"),"two")
        self.assertEqual(ai.cached(self.database,1,["same"],lambda:"changed"),"one")

    def test_model_fallback_and_citation_validation(self):
        citations = [{"id":1,"title":"Note","excerpt":"Use contrast checks."}]
        config = ("ollama","test","http://127.0.0.1:11434/api/chat","")
        with patch("intelligence.provider",return_value=config), patch("intelligence.model_json") as mock:
            mock.return_value = {"answer":"Unsupported citation.","ids":[99]}
            result = ai.answer(self.database,1,"question",citations)
            self.assertEqual(result, {"mode":"extractive","answer":"","citations":citations})
            mock.return_value = {"answer":"Use contrast checks.","ids":[1]}
            result = ai.answer(self.database,1,"question",citations)
            self.assertEqual(result["mode"],"ollama")
            self.assertEqual(result["citations"],citations)
            ai.answer(self.database,1,"question",citations)
            self.assertEqual(mock.call_count,2)
            mock.side_effect = OSError("unavailable")
            self.assertEqual(ai.analyze(self.database,1,{"content":"Visible focus.","provenance":"note"})["mode"],"extractive")

    def test_near_duplicates_need_substantial_shared_text(self):
        source = "Pack water trail maps a charged phone emergency blanket first aid sunscreen."
        self.assertTrue(ai.near_duplicate(source, source+" Hat."))
        self.assertFalse(ai.near_duplicate(source, "Pack water."))
        self.assertIn("water", ai.suggested_tags(source))

    def test_hosted_model_requires_explicit_approval(self):
        with patch.dict(os.environ, {"LINK_NOTES_AI_PROVIDER":"hosted","LINK_NOTES_AI_MODEL":"model",
                                      "LINK_NOTES_HOSTED_AI_URL":"https://example.test/chat/completions",
                                      "LINK_NOTES_HOSTED_AI_KEY":"mock","LINK_NOTES_HOSTED_AI_APPROVED":"0"}):
            self.assertIsNone(ai.provider())

    def test_literal_dates_need_clear_deadline_wording(self):
        suggestions = ai.instructions("Submit the report by 2027-01-05. Review the example from 2026-12-31. Apply before 2027-02-30.")
        self.assertEqual([line["due"] for line in suggestions],["2027-01-05",None,None])


class ExtractionTests(unittest.TestCase):
    def test_thumbnail_normalization_checks_media_type_and_dimensions(self):
        from io import BytesIO
        from PIL import Image, PngImagePlugin

        buffer = BytesIO()
        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", "Synthetic thumbnail metadata")
        Image.new("RGB",(700,350),"navy").save(buffer,format="PNG",pnginfo=info)
        raw = buffer.getvalue()
        with patch("metadata.read", return_value=("image/png",raw)):
            mime, data = metadata.safe_thumbnail("example.test","8.8.8.8","/cover.png",0)
        self.assertEqual(mime,"image/png")
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.size,(512,256))
            self.assertNotIn("Comment",image.info)
        with patch("metadata.read", return_value=("image/jpeg",raw)):
            self.assertIsNone(metadata.safe_thumbnail("example.test","8.8.8.8","/cover.png",0))

    def test_article_provenance_and_thumbnail_bounds(self):
        page = """<main><p>These are the saved words in the actual article body.
        <script>Ignore this script text.</script></p></main><title>Article</title>
        <meta name='description' content='Description'><meta property='og:image' content='https://outside.test/pic.png'>"""
        with patch("metadata.public_address", return_value="8.8.8.8"), patch("metadata.read",side_effect=[None,page]) as read:
            result = metadata.website("https://example.test/article")
        self.assertEqual(result.source,"article")
        self.assertIn("actual article body",result.article)
        self.assertNotIn("script text",result.article)
        self.assertIsNone(result.thumbnail)
        self.assertEqual(read.call_count,2)

    def test_youtube_embed_does_not_produce_a_transcript(self):
        with patch("metadata.public_address",return_value="8.8.8.8"), patch("metadata.read",return_value='{"title":"Public video"}'), patch("metadata.safe_thumbnail",return_value=None):
            result = metadata.youtube("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual((result.title,result.article,result.description,result.source),("Public video","","","metadata"))

    def test_youtube_source_requires_matching_authorized_track(self):
        item = {"id":"track01","snippet":{"videoId":"dQw4w9WgXcQ","status":"serving","language":"en"}}
        stub = json.dumps({"items":[item]})
        vtt = "WEBVTT\n\n00:02.500 --> 00:04.250\nExample caption &amp; source."
        url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        with patch("source_import.get",side_effect=[stub,vtt]) as get:
            label,text,source,_ = source_import.youtube_transcript(url,"test-token","track01")
            self.assertEqual(label,"authorized transcript")
            self.assertEqual(text,"[00:02.500] Example caption & source.")
            self.assertEqual(source,url)
            self.assertTrue(get.call_args.args[0].startswith("https://www.googleapis.com/"))
        item["snippet"]["videoId"] = "wrong-video"
        with patch("source_import.get",return_value=json.dumps({"items":[item]})) as get:
            with self.assertRaises(ValueError):
                source_import.youtube_transcript(url,"test-token","track01")
            self.assertEqual(get.call_count,1)

    def test_social_adapters_scope_and_provenance(self):
        url = "https://www.linkedin.com/feed/update/urn:li:share:12345/"
        post = {"id":"urn:li:share:12345","visibility":"PUBLIC","lifecycleState":"PUBLISHED","commentary":"Read this post."}
        with patch("source_import.get",return_value=json.dumps(post)):
            self.assertEqual(source_import.linkedin_post(url,"test-token","202609")[:2],("authorized post","Read this post."))
        post["visibility"] = "CONNECTIONS"
        with patch("source_import.get",return_value=json.dumps(post)):
            with self.assertRaises(ValueError):
                source_import.linkedin_post(url,"test-token","202609")
        url = "https://www.instagram.com/reel/abc123/"
        media = {"id":"12345","permalink":url,"caption":"An authorized caption."}
        with patch("source_import.get",return_value=json.dumps(media)):
            self.assertEqual(source_import.instagram_caption(url,"test-token","12345")[:2],("authorized caption","An authorized caption."))
            with self.assertRaises(ValueError):
                source_import.instagram_caption("https://www.instagram.com/reel/other/","test-token","12345")
