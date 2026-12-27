#!/usr/bin/env bash
set -Eeuo pipefail
sha=${1:?commit required}
[[ $sha =~ ^[0-9a-f]{40}$ ]]
root=/opt/quantora
release="$root/releases/$sha"
[[ $(pwd -P) == "$release" ]]
exec 9>/var/lock/quantora-deploy
flock -n 9
export RELEASE_SHA="$sha"
compose() { docker compose -p quantora -f "$release/compose.production.yaml" "$@"; }
test -s "$root/.env"
compose config --quiet
compose build backend
compose pull postgres
previous=$(readlink -e "$root/current" || true)
old_image=$(docker inspect -f '{{.Config.Image}}' quantora-backend-1)
if [[ "$previous" == "$release" && "$old_image" == "quantora-release:$sha" ]]; then
    curl -fsS http://127.0.0.1:8010/api/overview >/dev/null
    exit 0
fi
backup="$root/backups/$(date -u +%Y%m%dT%H%M%SZ)-$sha"
mkdir -p "$backup"
chmod 700 "$root/backups" "$backup"
cp /etc/nginx/sites-available/quantora-ai.duckdns.org "$backup/nginx"
cp /var/www/quantora/index.html "$backup/index.html"
cp "$root/compose.yaml" "$backup/legacy-compose.yaml"
switched=0
rollback() {
    result=$?
    trap - EXIT
    if (( result != 0 && switched )); then
        cp "$backup/index.html" /var/www/quantora/index.html
        compose stop backend || true
        if [[ -n "$previous" && -f "$previous/compose.production.yaml" ]]; then
            RELEASE_SHA=$(basename "$previous") docker compose -p quantora -f "$previous/compose.production.yaml" up -d --no-build backend || true
        else
            docker compose -p quantora -f "$root/compose.yaml" -f "$root/compose.override.yaml" up -d --no-build backend || true
        fi
    fi
    cp "$backup/nginx" /etc/nginx/sites-available/quantora-ai.duckdns.org
    nginx -t && systemctl reload nginx
    rm -f "$root/.local/deploying"
    exit "$result"
}
trap rollback EXIT
# Block new browser requests during draining, backup and replacement.
sed -i '/server_name quantora-ai.duckdns.org;/a\    if (-f /opt/quantora/.local/deploying) { return 503; }' /etc/nginx/sites-available/quantora-ai.duckdns.org
nginx -t
systemctl reload nginx
touch "$root/.local/deploying"
# Current releases expose their status. For the first deployment inspect legacy jobs.
python3 scripts/wait_idle.py
docker stop quantora-backend-1
switched=1
tar -czf "$backup/sqlite.tar.gz" -C "$root" .local
if docker ps --format '{{.Names}}' | grep -qx quantora-postgres-1; then
    docker exec quantora-postgres-1 pg_dump -U postgres -Fc quantora > "$backup/postgres.dump"
fi
compose up -d --no-build backend
ready=0
for i in {1..60}; do
    if curl -fsS --max-time 3 http://127.0.0.1:8010/api/overview >/dev/null; then ready=1; break; fi
    sleep 2
done
(( ready ))
install -m 644 "$release/frontend/dist/index.html" /var/www/quantora/index.html
rm -f "$root/.local/deploying"
curl --noproxy '*' -fsS --max-time 15 --resolve quantora-ai.duckdns.org:443:127.0.0.1 https://quantora-ai.duckdns.org/api/overview >/dev/null
curl --noproxy '*' -fsS --max-time 15 --resolve quantora-ai.duckdns.org:443:127.0.0.1 https://quantora-ai.duckdns.org/ | cmp - "$release/frontend/dist/index.html"
cp "$backup/nginx" /etc/nginx/sites-available/quantora-ai.duckdns.org
nginx -t
systemctl reload nginx
ln -sfn "$release" "$root/current"
switched=0
trap - EXIT
echo "Deployed $sha"
# Delete only the backup and previous release belonging to this rollout.
python3 "$release/scripts/clean_previous.py" "$sha" "$previous" "$backup" "$old_image"

