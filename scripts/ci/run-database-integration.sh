#!/usr/bin/env bash
set -euo pipefail
# Both databases live on an internal CI network without published ports.
# SQL Server is optional and needs explicit authorization to accept its EULA.
mode=${1:-postgis}
[[ "$mode" == 'postgis' || "$mode" == 'mssql' ]]
if [[ "$mode" == 'mssql' ]]; then
  : "${WASTD_SQL_TEST_EULA:?Explicit authorization of SQL Server Developer EULA is required}"
  [[ "$WASTD_SQL_TEST_EULA" == 'Y' ]]
fi
cleanup() {
  rc=$?
  if [[ "$rc" != 0 ]]; then
    docker logs wastd-uat-sql 2>/dev/null | tail -50 || true
    docker logs wastd-uat-pg 2>/dev/null | tail -30 || true
  fi
  docker rm -f wastd-uat-sql wastd-uat-pg >/dev/null 2>&1 || true
  docker network rm wastd-uat >/dev/null 2>&1 || true
}
trap cleanup EXIT
sql_image=mcr.microsoft.com/mssql/server:2022-latest
pg_image=postgis/postgis:16-3.5-alpine
if [[ "$mode" == mssql ]]; then docker pull "$sql_image"; fi
docker pull "$pg_image"
# Synthetic, ephemeral credentials, never repository secrets.
# Generate a policy-compliant password at runtime without a literal credential.
read -r sql_password < <(printf 'Aa1!%s\n' "$(openssl rand -hex 24)")
read -r pg_password < <(openssl rand -hex 24)
read -r django_key < <(openssl rand -hex 32)
docker network create --internal wastd-uat
docker run -d --name wastd-uat-pg --network wastd-uat --network-alias uat-pg \
  --tmpfs /var/lib/postgresql/data -e POSTGRES_PASSWORD="$pg_password" -e POSTGRES_DB=wastd_uat "$pg_image"
if [[ "$mode" == mssql ]]; then
  docker run -d --name wastd-uat-sql --network wastd-uat --network-alias uat-sql \
    -e ACCEPT_EULA=Y -e MSSQL_PID=Developer -e MSSQL_SA_PASSWORD="$sql_password" "$sql_image"
  for attempt in {1..60}; do
  if docker exec wastd-uat-sql /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$sql_password" -C -b -Q 'SELECT 1' >/dev/null 2>&1; then break; fi
  sleep 2
done
  docker exec wastd-uat-sql /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$sql_password" -C -b -Q 'CREATE DATABASE wastd_uat'
fi
for attempt in {1..30}; do
  if docker exec wastd-uat-pg pg_isready -U postgres -d wastd_uat; then break; fi
  sleep 2
done
docker exec wastd-uat-pg pg_isready -U postgres -d wastd_uat
# Feed test code through stdin: no source checkout, bind mount, or external network
# required inside the candidate runtime image. Local file storage is ephemeral.
docker run --rm -i --network wastd-uat --tmpfs /app/media:uid=1000,gid=1000 \
  -e DATABASE_URL="postgis://postgres:$pg_password@uat-pg:5432/wastd_uat" \
  -e UAT_POSTGIS_ONLY="$([[ "$mode" == postgis ]] && echo true || echo false)" \
  -e DB_HOST=uat-sql -e DB_NAME=wastd_uat -e DB_PORT=1433 -e DB_USERNAME=sa -e DB_PASSWORD="$sql_password" \
  -e 'DB_EXTRA_PARAMS=Encrypt=yes;TrustServerCertificate=yes' \
  -e LOCAL_MEDIA_STORAGE=true -e ALLOWED_HOSTS=localhost -e SECRET_KEY="$django_key" \
  wastd:pr-validation python - < scripts/ci/test-database-integration.py
