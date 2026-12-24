import asyncio
import threading
import time
from contextlib import asynccontextmanager
from collections import OrderedDict

from metadata import extract
from intelligence import suggested_tags


class RateLimit:
    def __init__(self):
        self.buckets = OrderedDict()
        self.lock = threading.Lock()

    def allow(self, key, limit, period=60):
        now = time.monotonic()
        with self.lock:
            count, expiry = self.buckets.pop(key, (0, now + period))
            if now >= expiry:
                count, expiry = 0, now + period
            self.buckets[key] = (count + 1, expiry)
            while len(self.buckets) > 4096:
                self.buckets.popitem(last=False)
            return count < limit


def metadata_worker(db, extractive, *, storage=None):
    with db() as conn:
        item = conn.execute("SELECT id,owner,url,platform,title FROM items WHERE job='queued' ORDER BY id LIMIT 1").fetchone()
    if not item:
        return
    try:
        result = extract(item["url"], item["platform"])
    except (OSError, ValueError):
        with db() as conn:
            conn.execute("UPDATE items SET job='failed' WHERE id=? AND owner=? AND job='queued'", (item["id"],item["owner"]))
        return
    from urllib.parse import urlsplit
    content = result.article or result.description
    mime, thumbnail = result.thumbnail or (None, None)
    with db() as conn:
        if storage:
            conn.scope(item["owner"],write=True)
            if not conn.execute("SELECT 1 FROM items WHERE id=? AND job='queued'", (item["id"],)).fetchone():
                return
            key,checksum = storage.store(item["owner"],mime,thumbnail)
            columns, blob = "thumbnail_key=?,thumbnail_sha256=?", (key,checksum)
        else:
            columns, blob = "thumbnail=?", (thumbnail,)
        conn.execute(
            f"""UPDATE items SET job='ready',
               title=CASE WHEN title=? AND title IN (?, 'YouTube video') AND ?<>'' THEN ? ELSE title END,
               content=CASE WHEN content='' AND ?<>'' THEN ? ELSE content END,
               provenance=CASE WHEN content='' AND ?<>'' THEN ? ELSE provenance END,
               source_url=CASE WHEN content='' AND ?<>'' THEN ? ELSE source_url END,
               summary=CASE WHEN content='' AND summary='' THEN ? ELSE summary END,
               tags=CASE WHEN content='' AND tags='' THEN ? ELSE tags END,
               {columns},thumbnail_mime=?,metadata_description=?
               WHERE id=? AND owner=? AND job='queued'""",
            (item["title"], urlsplit(item["url"]).hostname, result.title, result.title, content, content,
             content or result.title, result.source, content or result.title, result.source_url, extractive(content),
             ", ".join(suggested_tags(content)), *blob, mime, result.description, item["id"],item["owner"]),
        )


def lifespan_for(enabled, worker):
    @asynccontextmanager
    async def lifespan(_):
        async def poll():
            while True:
                await asyncio.to_thread(worker)
                await asyncio.sleep(5)
        job = asyncio.create_task(poll()) if enabled else None
        try:
            yield
        finally:
            if job:
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)
    return lifespan
