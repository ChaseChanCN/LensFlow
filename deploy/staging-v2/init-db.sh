#!/bin/sh
set -eu
# Generated identifiers and hex passwords are validated before Compose execution.
psql --username "$POSTGRES_USER" --dbname postgres --set ON_ERROR_STOP=1 \
  --set app_user="$S1_DB_USER" --set app_password="$S1_DB_PASSWORD" --set app_db="$S1_DB_NAME" --set marker="$S1_OWNER_MARKER" <<'SQL'
CREATE ROLE :"app_user" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'app_password';
CREATE DATABASE :"app_db" OWNER :"app_user" TEMPLATE template0 ENCODING 'UTF8';
COMMENT ON DATABASE :"app_db" IS :'marker';
REVOKE ALL ON DATABASE :"app_db" FROM PUBLIC;
SQL
