ALTER TABLE books ADD COLUMN icon TEXT NOT NULL DEFAULT '';
ALTER TABLE items ADD COLUMN source_url TEXT;
ALTER TABLE items ADD COLUMN thumbnail BLOB;
ALTER TABLE items ADD COLUMN thumbnail_mime TEXT;
CREATE TABLE ai_cache (
    owner INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
    cache_key TEXT NOT NULL,
    payload TEXT NOT NULL,
    created INTEGER NOT NULL,
    PRIMARY KEY(owner,cache_key)
);
