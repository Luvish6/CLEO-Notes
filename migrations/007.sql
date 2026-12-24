ALTER TABLE books ADD COLUMN travel_destination TEXT NOT NULL DEFAULT '';
CREATE TABLE travel_suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    item INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    category TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','confirmed','rejected')),
    UNIQUE(book,item,name_key)
);
CREATE INDEX travel_suggestions_book ON travel_suggestions(book,status);
CREATE TABLE travel_places (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    suggestion INTEGER UNIQUE REFERENCES travel_suggestions(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('attractions','restaurants','hotels','activities','transport')),
    notes TEXT NOT NULL DEFAULT '',
    visited INTEGER NOT NULL DEFAULT 0,
    rating INTEGER CHECK(rating BETWEEN 1 AND 5),
    latitude REAL,
    longitude REAL,
    map_reference TEXT NOT NULL DEFAULT '',
    coordinate_source TEXT NOT NULL DEFAULT '' CHECK(coordinate_source IN ('','osm_node','confirmed_pin')),
    CHECK((latitude IS NULL AND longitude IS NULL AND coordinate_source = '' AND map_reference = '') OR
          (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND
           longitude BETWEEN -180 AND 180 AND coordinate_source <> '' AND map_reference <> '')),
    UNIQUE(id,book)
);
CREATE INDEX travel_places_book ON travel_places(book);
CREATE TABLE travel_stops (
    book INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    place INTEGER NOT NULL,
    day INTEGER NOT NULL CHECK(day BETWEEN 1 AND 60),
    position INTEGER NOT NULL CHECK(position >= 0),
    PRIMARY KEY(book,day,place),
    UNIQUE(book,day,position),
    FOREIGN KEY(place,book) REFERENCES travel_places(id,book) ON DELETE CASCADE
);
