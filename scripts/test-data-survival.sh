#!/usr/bin/env bash
# Initialize Postgres and Redis with the previous images, then start the new images
# on the same volumes and confirm the rows and keys are still there.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OLD_PG="postgres:19.0-alpine@sha256:6b82e2d3451fb17269ec8993e3aaad8e02f8d729c8c207a0a3cb83a3e938b6b8"
OLD_REDIS="redis:8.12-alpine@sha256:7c001f908c1ff6b7cb87fabf75dce17abea4de0f4a4a1e26d94a43a7c2a4ddb2"
NEW_PG="raptorscout-survival-postgres"
NEW_REDIS="raptorscout-survival-redis"
PG_VOL="raptorscout-survival-pg"
REDIS_VOL="raptorscout-survival-redis"
NET="raptorscout-survival"

cleanup() {
  docker rm -f survival-pg survival-redis >/dev/null 2>&1 || true
  docker volume rm -f "$PG_VOL" "$REDIS_VOL" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT
cleanup

docker network create "$NET" >/dev/null
docker volume create "$PG_VOL" >/dev/null
docker volume create "$REDIS_VOL" >/dev/null

docker run -d --name survival-pg --network "$NET" \
  -e POSTGRES_USER=raptorscout -e POSTGRES_PASSWORD=raptorscout -e POSTGRES_DB=raptorscout \
  -v "$PG_VOL":/var/lib/postgresql \
  "$OLD_PG" >/dev/null

for _ in $(seq 1 60); do
  docker exec survival-pg psql -U raptorscout -d raptorscout -c "SELECT 1" >/dev/null 2>&1 && break
  sleep 1
done
docker exec survival-pg psql -U raptorscout -d raptorscout -c "CREATE TABLE survival_check (id int primary key, note text); INSERT INTO survival_check VALUES (1, 'kept');"
docker exec survival-pg psql -U raptorscout -d raptorscout -tAc "SHOW data_directory;"
docker stop survival-pg >/dev/null
docker rm survival-pg >/dev/null

docker build -t "$NEW_PG" "$ROOT/postgres"
docker run -d --name survival-pg --network "$NET" \
  -e POSTGRES_USER=raptorscout -e POSTGRES_PASSWORD=raptorscout -e POSTGRES_DB=raptorscout \
  -e PGDATA=/var/lib/postgresql/19/docker \
  -v "$PG_VOL":/var/lib/postgresql \
  "$NEW_PG" >/dev/null

for _ in $(seq 1 60); do
  docker exec survival-pg psql -U raptorscout -d raptorscout -c "SELECT 1" >/dev/null 2>&1 && break
  sleep 1
done
note="$(docker exec survival-pg psql -U raptorscout -d raptorscout -tAc "SELECT note FROM survival_check WHERE id = 1;")"
test "$note" = "kept"
echo "postgres data survived"

docker run -d --name survival-redis --network "$NET" \
  -v "$REDIS_VOL":/data \
  "$OLD_REDIS" redis-server --appendonly yes >/dev/null
for _ in $(seq 1 20); do
  docker exec survival-redis redis-cli ping | grep -q PONG && break
  sleep 1
done
docker exec survival-redis redis-cli SET survival kept >/dev/null
docker exec survival-redis redis-cli SAVE >/dev/null
docker stop survival-redis >/dev/null
docker rm survival-redis >/dev/null

docker build -t "$NEW_REDIS" "$ROOT/redis"
docker run -d --name survival-redis --network "$NET" --user 0 \
  -v "$REDIS_VOL":/data \
  "$NEW_REDIS" --appendonly yes >/dev/null
for _ in $(seq 1 20); do
  docker exec survival-redis redis-cli ping | grep -q PONG && break
  sleep 1
done
value="$(docker exec survival-redis redis-cli GET survival)"
test "$value" = "kept"
echo "redis data survived"
