#!/usr/bin/env bash
# One-time setup in the cluster: the database "games" and the Secret "games-api".
#   services/api/deploy/setup.sh
#
# Makes up the passwords itself and never prints them. Needs kubectl with access to the cluster.
# Stops without changing anything if the Secret already exists. Safe to run again if it failed.
set -euo pipefail

if [[ -n "$(kubectl -n games get secret games-api --ignore-not-found -o name)" ]]; then
  echo "Secret games-api already exists in namespace games. Nothing to do."
  exit 0
fi

random() { head -c 32 /dev/urandom | od -An -vtx1 | tr -d ' \n'; }
password="$(random)"

# Runs in the pod: psql as the superuser, with the password the image keeps in a variable or a file.
# shellcheck disable=SC2016
as_superuser='
  file="${POSTGRES_POSTGRES_PASSWORD_FILE:-${POSTGRES_PASSWORD_FILE:-/dev/null}}"
  export PGPASSWORD="${POSTGRES_POSTGRES_PASSWORD:-${POSTGRES_PASSWORD:-$(cat "$file")}}"
  exec psql -U postgres -d postgres -v ON_ERROR_STOP=1 -q'

echo "Creating the database and role games ..."
kubectl -n database exec -i postgres-postgresql-0 -- sh -c "$as_superuser" <<SQL
select 'create role games login connection limit 10'
  where not exists (select from pg_roles where rolname = 'games') \gexec
alter role games password '$password';
select 'create database games owner games'
  where not exists (select from pg_database where datname = 'games') \gexec
SQL

echo "Creating the Secret games-api ..."
kubectl -n games create secret generic games-api --from-env-file=/dev/stdin <<ENV
DATABASE_URL=postgres://games:$password@postgres-postgresql.database.svc.cluster.local:5432/games
SECRET_KEY=$(random)
ENV

echo "Done. Remember to add the database games to the Postgres backups."
