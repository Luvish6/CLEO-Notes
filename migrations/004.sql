ALTER TABLE items ADD COLUMN file_hash TEXT;
ALTER TABLE items ADD COLUMN ocr_text TEXT NOT NULL DEFAULT '';
CREATE UNIQUE INDEX IF NOT EXISTS item_owner_file_hash ON items(owner,file_hash) WHERE file_hash IS NOT NULL;
CREATE TABLE IF NOT EXISTS pdf_pages(
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    page INTEGER NOT NULL CHECK(page BETWEEN 1 AND 60),
    text TEXT NOT NULL,
    PRIMARY KEY(item_id,page)
);
