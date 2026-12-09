CREATE TABLE IF NOT EXISTS study_progress(
    book INTEGER NOT NULL,
    owner INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    correct INTEGER NOT NULL DEFAULT 0,
    reviews INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(owner,book,question),
    FOREIGN KEY(book,owner) REFERENCES books(id,owner) ON DELETE CASCADE
);
