CREATE TABLE capture_scopes (
    owner INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    scope TEXT NOT NULL UNIQUE
);
CREATE TABLE capture_receipts (
    owner INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    capture_id TEXT NOT NULL,
    payload_digest TEXT NOT NULL,
    item INTEGER REFERENCES items(id) ON DELETE SET NULL,
    duplicate INTEGER NOT NULL,
    PRIMARY KEY(owner,capture_id)
);
