#!/usr/bin/env bash
set -euo pipefail
umask 077

expected_sha=${1:?Pass the verified merge SHA}
cd "$HOME/companywatch"
test "$(git branch --show-current)" = main
test -z "$(git status --porcelain)"
test "$(stat -c '%a' .env.production)" = 600
git fetch origin main
test "$(git rev-parse FETCH_HEAD)" = "$expected_sha"
git merge-base --is-ancestor HEAD "$expected_sha"

prod() {
  sudo -n COMPANYWATCH_M2_MIGRATE=1 docker compose --env-file .env.production \
    -f compose.prod.yaml -p companywatch-live "$@"
}

mysql_query() {
  prod exec -T db sh -ec 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -N -B "$MYSQL_DATABASE"'
}

snapshot_state() {
  mysql_query <<'SQL'
SELECT v.edition, v.id, COUNT(r.version_id)
FROM etl_versions v LEFT JOIN company_version_rows r ON r.version_id = v.id
WHERE v.state = 'published'
GROUP BY v.edition, v.id ORDER BY v.edition, v.id;
SELECT v.edition, v.id
FROM dataset_publications p JOIN etl_versions v ON v.id = p.current_version_id;
SQL
}

# Pause ingestion and publication before running this script.
prod config --quiet
test "$(mysql_query <<<'SELECT COUNT(*) FROM etl_staging_rows;')" = 0
before=$(snapshot_state)
test -n "$before"
backup_dir="$HOME/.local/share/companywatch-backups"
install -d -m 700 "$backup_dir"
backup=$(mktemp --suffix=.sql.gz.part \
  "$backup_dir/companywatch-$(date -u +%Y%m%dT%H%M%SZ).XXXXXXXX")
prod exec -T db sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysqldump -uroot --single-transaction --quick --no-tablespaces --set-gtid-purged=OFF --skip-add-drop-table "$MYSQL_DATABASE"' \
  | gzip > "$backup"
gzip -t "$backup"
mv -- "$backup" "${backup%.part}"
printf 'Verified backup %s\n' "${backup%.part}"

git merge --ff-only "$expected_sha"
test "$(git rev-parse HEAD)" = "$expected_sha"
prod config --quiet
prod pull db caddy
caddy_image=$(prod config --images | awk '/^caddy:/{print}')
test -n "$caddy_image"
sudo -n docker run --rm --network none \
  --mount "type=bind,src=$PWD/deploy/Caddyfile,dst=/etc/caddy/Caddyfile,readonly" \
  "$caddy_image" caddy validate --config /etc/caddy/Caddyfile

work=$(mktemp -d)
release_tag=${work##*/}
asset_tmp=
index_tmp=

cleanup() {
  if [[ -n "$asset_tmp" ]]; then sudo -n rm -f -- "$asset_tmp"; fi
  if [[ -n "$index_tmp" ]]; then sudo -n rm -f -- "$index_tmp"; fi
  sudo -n rm -rf -- "$work"
}
trap cleanup EXIT

sudo -n docker build --target static --output "type=local,dest=$work/dist" ./frontend
sudo -n chown -R -- "$(id -u):$(id -g)" "$work/dist"
test -s "$work/dist/index.html"

sudo -n install -d -m 0755 -- frontend/dist frontend/dist/assets
shopt -s nullglob
assets=("$work/dist/assets/"*)
test "${#assets[@]}" -gt 0
for asset in "${assets[@]}"; do
  target="frontend/dist/assets/${asset##*/}"
  asset_tmp="$target.$release_tag.tmp"
  sudo -n install -m 0644 -- "$asset" "$asset_tmp"
  sudo -n mv -fT -- "$asset_tmp" "$target"
  asset_tmp=
done

index_tmp="frontend/dist/.index.$release_tag.tmp"
sudo -n install -m 0644 -- "$work/dist/index.html" "$index_tmp"

prod up -d --build --force-recreate --wait --wait-timeout 180
test "$(snapshot_state)" = "$before"

base=https://companywatch-sf.austriaeast.cloudapp.azure.com
test "$(curl -fsS --max-time 20 "$base/health/ready")" = '{"status":"ready"}'
for path in /openapi.json /api/web/v1/versions /api/web/v1/saved-views /api/web/v1/diff/summary; do
  curl -fsS --max-time 20 -o /dev/null "$base$path"
done
curl -fsS --max-time 20 -o "$work/smoke.csv" \
  "$base/api/web/v1/companies/export.csv?name=companywatch-deploy-smoke-no-match"
test "$(od -An -N3 -tx1 "$work/smoke.csv" | xargs)" = 'ef bb bf'
curl -fsS --max-time 20 -D "$work/xlsx.headers" -o "$work/smoke.xlsx" \
  "$base/api/web/v1/companies/export.xlsx?name=companywatch-deploy-smoke-no-match"
grep -qiF 'content-type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' \
  "$work/xlsx.headers"
test "$(od -An -N4 -tx1 "$work/smoke.xlsx" | xargs)" = '50 4b 03 04'
prod exec -T api python -c '
from io import BytesIO
from sys import stdin
from openpyxl import load_workbook

sheet = load_workbook(BytesIO(stdin.buffer.read())).active
assert [cell.value for cell in sheet[1]] == [
    "EUID", "CUI", "Nr. înmatriculare", "Denumire", "Formă juridică",
    "Județ", "Localitate", "Data înmatriculării",
]
assert all(cell.font.bold for cell in sheet[1])
assert sheet.freeze_panes == "A2"
' < "$work/smoke.xlsx"

sudo -n mv -fT -- "$index_tmp" frontend/dist/index.html
index_tmp=
for path in / /rezultate /vizualizari; do
  curl -fsS --max-time 20 "$base$path" | cmp -- "$work/dist/index.html" -
done
prod ps -a
