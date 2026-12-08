#!/bin/sh
set -eu

HOST="${DB_URL%%:*}"
PORT="${DB_URL##*:}"
if [ "$HOST" = "$PORT" ]; then
  PORT=3306
fi

export ONTOP_DB_URL="jdbc:mariadb://${HOST}:${PORT}/malipo_clustering?sslMode=REQUIRED"
export ONTOP_DB_USER="${DB_USER}"
export ONTOP_DB_PASSWORD="${DB_PASSWORD}"
export ONTOP_DB_DRIVER="org.mariadb.jdbc.Driver"
export ONTOP_ONTOLOGY_FILE="/opt/ontop/input/malipo-insights.tbox.ttl"
export ONTOP_MAPPING_FILE="/opt/ontop/input/malipo-r2rml.ttl"
export ONTOP_DEV_MODE="${ONTOP_DEV_MODE:-true}"

exec /opt/ontop/entrypoint.sh
