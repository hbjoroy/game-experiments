# One-time setup of the games API: sign-in in Authentik, the database "games" and the Secret "games-api".
#
#   powershell -ExecutionPolicy Bypass -File services/api/deploy/setup.ps1      (Windows)
#   pwsh services/api/deploy/setup.ps1                                          (elsewhere)
#
# Needs kubectl with access to the cluster, and nothing else: passwords are made up here and never
# shown. Safe to run again: Authentik is brought in line with authentik-blueprint.yaml, and the
# database and Secret are left alone once the Secret exists.
#
# Windows PowerShell 5.1 drops double quotes from arguments and may add a byte order mark and
# carriage returns to what it pipes. So: no double quotes in the commands for the pods, plain ASCII in
# this file, and the pods throw away the first line and any carriage returns.
$ErrorActionPreference = 'Stop'

function Stop-Unless-Ok([string] $Problem) {
    if ($LASTEXITCODE -ne 0) {
        Write-Host $Problem -ForegroundColor Red
        exit 1
    }
}

function New-Random {
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    -join ($bytes | ForEach-Object { $_.ToString('x2') })
}

$context = kubectl config current-context
Stop-Unless-Ok 'kubectl has no cluster to talk to. Nothing was changed.'
Write-Host "Cluster: $context"

# The blueprint is checked first and applied in one transaction, so it is all or nothing.
Write-Host 'Setting up sign-in in Authentik ...'
$blueprint = [Convert]::ToBase64String([IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'authentik-blueprint.yaml')))
$program = @"
# thrown away
import base64, sys
from authentik.blueprints.v1.importer import Importer
importer = Importer.from_string(base64.b64decode('$blueprint').decode())
valid, logs = importer.validate()
if not valid or not importer.apply():
    for log in logs:
        print(log.log_level, log.event, log.attributes)
    sys.exit('Authentik refused the blueprint.')
print('Sign-in is ready.')
"@
# The grep hides Authentik's own start-up log.
$program | kubectl -n authentik exec -i deploy/authentik-worker -- bash -c 'set -o pipefail; ak shell -v 0 -c ''import sys; sys.stdin.readline(); exec(sys.stdin.read())'' 2>&1 | grep -v ^{'
Stop-Unless-Ok 'Setting up Authentik failed. Nothing was changed.'

$existing = kubectl -n games get secret games-api --ignore-not-found -o name
Stop-Unless-Ok 'Looking for the Secret games-api failed. The database was not touched.'
if ($existing) {
    Write-Host 'Secret games-api already exists in namespace games: leaving the database and Secret alone.'
    exit 0
}

Write-Host 'Creating the database and role games ...'
$password = New-Random
$sql = @"
-- thrown away
select 'create role games login connection limit 10'
  where not exists (select from pg_roles where rolname = 'games') \gexec
alter role games password '$password';
select 'create database games owner games'
  where not exists (select from pg_database where datname = 'games') \gexec
"@
# psql as the superuser, with the password the image keeps in a variable or a file.
$sql | kubectl -n database exec -i postgres-postgresql-0 -- sh -c 'FILE=${POSTGRES_POSTGRES_PASSWORD_FILE:-${POSTGRES_PASSWORD_FILE:-/dev/null}}; PGPASSWORD=${POSTGRES_POSTGRES_PASSWORD:-${POSTGRES_PASSWORD:-$(cat $FILE)}}; export PGPASSWORD; tail -n +2 | tr -d ''\015'' | psql -U postgres -d postgres -v ON_ERROR_STOP=1 -q'
Stop-Unless-Ok 'Creating the database failed. Fix the problem and run this again.'

Write-Host 'Creating the Secret games-api ...'
kubectl -n games create secret generic games-api `
    "--from-literal=DATABASE_URL=postgres://games:$password@postgres-postgresql.database.svc.cluster.local:5432/games" `
    "--from-literal=SECRET_KEY=$(New-Random)"
Stop-Unless-Ok 'Creating the Secret failed. Fix the problem and run this again.'

Write-Host 'Done. Remember to add the database games to the Postgres backups.' -ForegroundColor Green
