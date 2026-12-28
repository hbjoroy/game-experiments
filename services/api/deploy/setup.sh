#!/usr/bin/env bash
# One-time setup of the games API: sign-in in Authentik, the database "games" and the Secret "games-api".
#   services/api/deploy/setup.sh
#
# Needs kubectl with access to the cluster, and nothing else: passwords are made up here and never
# shown. Safe to run again: Authentik is brought in line with authentik-blueprint.yaml, and the
# database and Secret are left alone once the Secret exists.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Checks the whole blueprint first and applies it in one transaction, so it is all or nothing.
echo "Setting up sign-in in Authentik ..."
kubectl -n authentik exec -i deploy/authentik-worker -- ak shell -v 0 -c '
import sys
from authentik.blueprints.v1.importer import Importer
importer = Importer.from_string(sys.stdin.read())
valid, logs = importer.validate()
if not valid or not importer.apply():
    for log in logs:
        print(log.log_level, log.event, log.attributes, file=sys.stderr)
    sys.exit("Authentik refused the blueprint. Nothing was changed.")
print("Sign-in is ready.")
' <"$here/authentik-blueprint.yaml" 2> >(grep -v '^{' >&2) # without Authentik's own start-up log

if [[ -n "$(kubectl -n games get secret games-api --ignore-not-found -o name)" ]]; then
  echo "Secret games-api already exists in namespace games: leaving the database and Secret alone."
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
