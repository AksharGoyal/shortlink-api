CREATE ROLE shortlink_migrator LOGIN PASSWORD 'migrator';  -- local-only passwords
CREATE ROLE shortlink_app LOGIN PASSWORD 'app';

ALTER DATABASE shortlink OWNER TO shortlink_migrator;
CREATE DATABASE shortlink_test OWNER shortlink_migrator;
