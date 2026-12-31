-- Local and CI databases only: create the same three roles that production has.
-- Postgres runs this file once, when the data volume is empty.
CREATE ROLE shortlink_migrator LOGIN PASSWORD 'migrator';  -- local-only passwords
CREATE ROLE shortlink_app LOGIN PASSWORD 'app';
CREATE ROLE shortlink_backup LOGIN PASSWORD 'backup';

ALTER DATABASE shortlink_test OWNER TO shortlink_migrator;
