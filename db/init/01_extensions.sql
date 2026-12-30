-- Extensions the booking schema relies on in Postgres.
-- The exclusion constraint migration also creates this extension,
-- so a database restored without the init scripts still converges.
CREATE EXTENSION IF NOT EXISTS btree_gist;
