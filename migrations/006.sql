ALTER TABLE tasks ADD COLUMN priority TEXT NOT NULL DEFAULT 'normal' CHECK(priority IN ('low','normal','high'));
ALTER TABLE users ADD COLUMN review_days TEXT NOT NULL DEFAULT '1,3,7';
