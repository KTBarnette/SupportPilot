# Mac Studio controlled staging runbook

Use the Studio, or the MacBook Pro only if authorized as the fallback. Use a fresh Compose project on the authorized host. [Release gates](CONSTRAINTS_AND_RELEASE_GATES.md) · [Binding image disposition](FINAL_SECURITY_DISPOSITION.md) · [Studio handoff prompt](FINAL_CRITICAL_PATH.md)

## Prepare the exact build

Requires Docker Desktop, Compose v2.24.4 or newer, working GitHub access, a supported image scanner, and a shell with strict error handling. Start in a private working directory. The handoff checkout is for reading docs. Keep runtime and staging files in separate directories.

~~~sh
umask 077
mkdir -p "$HOME/supportpilot-review"
cd "$HOME/supportpilot-review"
git clone --no-checkout git@github.com:KTBarnette/SupportPilot.git runtime
git -C runtime fetch origin codex/live-planner-closure
reviewed_sha=b1afba8ba12f463d01f1db1c0d87fcfba78377b3
test "$(git -C runtime rev-parse FETCH_HEAD)" = "$reviewed_sha"
git -C runtime switch --detach "$reviewed_sha"
test -z "$(git -C runtime status --porcelain)"
mkdir -m 700 staging
docker build --label "org.opencontainers.image.revision=$reviewed_sha" -t supportpilot-review-app:b1afba8 -f runtime/Dockerfile runtime
docker build --label "org.opencontainers.image.revision=$reviewed_sha" -t supportpilot-review-db:b1afba8 -f runtime/Dockerfile.postgres runtime
docker image inspect supportpilot-review-app:b1afba8 supportpilot-review-db:b1afba8 \
  --format '{{.Id}} {{.Os}}/{{.Architecture}} {{json .RepoDigests}} {{index .Config.Labels "org.opencontainers.image.revision"}}'
~~~

Use the existing checkout if the directory already exists, after verifying its remote, clean state, and SHA. Use distinct fresh directories if the name is already in use. Store the image ID and platform for each artifact and the registry manifest digest where present. A local image may have no registry manifest digest. Record this explicitly and verify the actual container image ID against the approved local image ID. A locally built label and the same Git SHA do not establish byte-identical images.

Scan new or changed images with a current scanner database. Export reports to private evidence, compare package/version/findings against the independent disposition, and obtain acceptance of the actual artifacts before publishing a route. For example:

~~~sh
trivy image --scanners vuln --format json --output app-trivy.json supportpilot-review-app:b1afba8
trivy image --scanners vuln --format json --output db-trivy.json supportpilot-review-db:b1afba8
~~~

Revise acceptance if new findings, runtime drift, or image identities cannot be reconciled. Do not import a filesystem export as an image. Pin edge images by digest and record their resolved platform identity and review their findings too.

## Staging files

Save the three blocks below in the private staging directory as `compose.review.yml`, `nginx.conf`, and `review.env`. Replace placeholders privately. Keep files out of Git. Use random URL-safe values for the DB password and app reviewer code, for example via `openssl rand -hex 32` redirected to a protected file. The URL-safe DB password must match both environment entries. Use mode 0600 for secrets. The app is never given the tunnel token.

Check that the connector subnet does not overlap existing Docker networks or an in-use route. If it does, pick a free private /28 and change the subnet, connector address, and proxy address consistently in Compose, NGINX, and the fixture. Compose network creation fails on overlapping Docker pools. Do not change unrelated networks. Keep the default database volume name scoped to a new Compose project. Stop if that name already points to an unrelated stack.

~~~yaml
services:
  db:
    image: "${REVIEW_DB_IMAGE:?Set the verified DB image reference}"
    pull_policy: never
    restart: unless-stopped
    environment:
      POSTGRES_DB: supportpilot
      POSTGRES_USER: supportpilot_review
      POSTGRES_PASSWORD: "${REVIEW_DB_PASSWORD:?Set the DB secret}"
      POSTGRES_HOST_AUTH_METHOD: scram-sha-256
      POSTGRES_INITDB_ARGS: "--auth-host=scram-sha-256"
    volumes:
      - database:/var/lib/postgresql/data
    networks:
      database:
        aliases: [postgres.railway.internal]
    healthcheck:
      test: [CMD, pg_isready, -h, 127.0.0.1, -U, supportpilot_review, -d, supportpilot]
      interval: 5s
      timeout: 3s
      retries: 20
  app:
    image: "${REVIEW_APP_IMAGE:?Set the verified app image reference}"
    pull_policy: never
    restart: unless-stopped
    user: "10001"
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    depends_on:
      db:
        condition: service_healthy
    environment:
      DATABASE_URL: "${REVIEW_DATABASE_URL:?Set the private database URL}"
      SUPPORTPILOT_ENV: production
      SUPPORTPILOT_ORIGIN: https://supportpilot.kylebarnette.app
      SUPPORTPILOT_REVIEWER_CODE: "${REVIEW_APP_CODE:?Set the private app admission code}"
      SUPPORTPILOT_RAG_MODE: offline
      SUPPORTPILOT_TOOLS: offline
      SUPPORTPILOT_ALLOW_PAID: "0"
      SUPPORTPILOT_LIVE_CHAT: "0"
      SUPPORTPILOT_LIVE_VOICE: "0"
      SUPPORTPILOT_RESERVATION_LIMIT_MILLS: "0"
      PORT: "8080"
    networks: [backend, database]
    healthcheck:
      test: [CMD, python, -c, "import urllib.request; request = urllib.request.Request('http://127.0.0.1:8080/api/ready', headers={'Host': 'supportpilot.kylebarnette.app'}); urllib.request.urlopen(request, timeout=3).close()"]
      interval: 5s
      timeout: 4s
      retries: 30
  proxy:
    image: nginx@sha256:dc48b7a872a79fb541ba5081d320b11b549231bc63ba465a7495afaa7d2ebcb8
    restart: unless-stopped
    depends_on:
      app:
        condition: service_healthy
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
    networks:
      connector:
        ipv4_address: 10.238.247.3
      backend: {}
  tunnel:
    image: cloudflare/cloudflared@sha256:b94b96edf2c9c4360f8879c8580cfaa99077f19c849ec595ca2f711b27d4f344
    profiles: [edge]
    restart: unless-stopped
    depends_on: [proxy]
    command: [tunnel, --no-autoupdate, run, --token-file, /run/secrets/tunnel_token]
    secrets: [tunnel_token]
    networks:
      connector:
        ipv4_address: 10.238.247.2
secrets:
  tunnel_token:
    file: ./tunnel-token
networks:
  connector:
    ipam:
      config:
        - subnet: 10.238.247.0/28
  backend:
  database:
    internal: true
volumes:
  database:
~~~

The app and PostgreSQL image variables accept the build tags above. Before each start, verify that the tags still resolve to the recorded local IDs and afterwards compare container image IDs. Locally assigned tags can move. For pulled images, use digest references and preload them before starting. The backend network supplies app egress for a later approved provider window. There is no host ingress or world-accessible DB on that network.

~~~nginx
worker_processes auto;
error_log /dev/stderr warn;
pid /var/run/nginx.pid;

events { worker_connections 256; }

http {
    log_format minimal '$request_method $status $request_time';
    access_log /dev/stdout minimal;
    resolver 127.0.0.11 valid=15s ipv6=off;

    set_real_ip_from 10.238.247.2;
    real_ip_header CF-Connecting-IP;
    map $realip_remote_addr $trusted_connector {
        default 0;
        10.238.247.2 1;
    }
    map $remote_addr $has_client_address {
        default 1;
        10.238.247.2 0;
    }
    map $http_upgrade $connection_upgrade {
        default upgrade;
        '' close;
    }
    limit_req_zone $binary_remote_addr zone=api_rate:1m rate=5r/s;
    limit_conn_zone $binary_remote_addr zone=api_connections:1m;

    server {
        listen 8080 default_server;
        server_name _;
        return 421;
    }
    server {
        listen 8080;
        server_name supportpilot.kylebarnette.app;
        if ($trusted_connector = 0) { return 403; }
        if ($has_client_address = 0) { return 403; }

        set $app_upstream app:8080;
        proxy_http_version 1.1;
        proxy_set_header Host supportpilot.kylebarnette.app;
        proxy_set_header Origin $http_origin;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Cf-Access-Jwt-Assertion "";
        proxy_set_header CF-Connecting-IP "";
        proxy_set_header X-Forwarded-For "";
        proxy_set_header X-Forwarded-Proto https;

        location / {
            proxy_pass http://$app_upstream;
        }
        location ~ ^/api(?:/|$) {
            limit_req zone=api_rate burst=10 nodelay;
            limit_req_status 429;
            limit_conn api_connections 8;
            limit_conn_status 429;
            proxy_buffering off;
            proxy_cache off;
            gzip off;
            proxy_hide_header Cache-Control;
            add_header Cache-Control "no-store" always;
            proxy_read_timeout 120s;
            proxy_pass http://$app_upstream;
        }
    }
}
~~~

~~~dotenv
REVIEW_APP_IMAGE=supportpilot-review-app:b1afba8
REVIEW_DB_IMAGE=supportpilot-review-db:b1afba8
REVIEW_DB_PASSWORD=REPLACE_IN_PRIVATE_FILE
REVIEW_DATABASE_URL=postgresql://supportpilot_review:REPLACE_IN_PRIVATE_FILE@postgres.railway.internal/supportpilot
REVIEW_APP_CODE=REPLACE_WITH_32_TO_128_URL_SAFE_CHARACTERS
~~~

## Verify private staging

From the staging directory, use a project name unique to this deployment. Replace `supportpilot-review` throughout if that project exists. Before starting, verify the two local build tags against the reviewed IDs and verify the resolved proxy image. If the proxy needs a pull, use the exact digest from the manifest. Leave the edge profile off.

~~~sh
dc() { docker compose -p supportpilot-review --env-file review.env -f compose.review.yml "$@"; }
dc config --quiet
dc up -d --no-build --wait --wait-timeout 180 db app proxy
dc exec -T proxy nginx -t
dc ps
for service in db app proxy; do
  docker inspect "$(dc ps -q "$service")" \
    --format '{{.Name}} {{.Image}} {{json .HostConfig.PortBindings}} {{json .NetworkSettings.Networks}}'
done
docker inspect "$(dc ps -q app)" \
  --format '{{.Config.User}} privileged={{.HostConfig.Privileged}} cap_add={{json .HostConfig.CapAdd}} devices={{json .HostConfig.Devices}} mounts={{json .Mounts}}'
dc exec -T app sh -c "id -u; awk '/^(CapEff|CapPrm|NoNewPrivs):/{print}' /proc/1/status; test ! -u /usr/bin/mount && test ! -g /usr/bin/mount && test ! -u /usr/bin/umount && test ! -g /usr/bin/umount"
dc exec -T app python -c 'import os; assert "OPENAI_API_KEY" not in os.environ; assert os.environ["SUPPORTPILOT_ALLOW_PAID"] == os.environ["SUPPORTPILOT_RESERVATION_LIMIT_MILLS"] == "0"'
dc exec -T app python -c 'import urllib.request as u; host = {"Host":"supportpilot.kylebarnette.app"}; [print(u.urlopen(u.Request("http://127.0.0.1:8080"+path, headers=host), timeout=3).read().decode()) for path in ("/api/health","/api/ready")]'
dc exec -T db psql -X -qAt -v ON_ERROR_STOP=1 -U supportpilot_review -d supportpilot -c 'SELECT reservations,chat_reservations,policy_seed_reservations FROM m1_voice_budget WHERE singleton;'
~~~

Require UID 10001, zero effective and permitted capabilities, `NoNewPrivs: 1`, empty app mounts and devices, no published ports, internal-only PostgreSQL, status `ok` and `ready`, and ledger `0|0|0`. The release entrypoint validates migration checksums under a database advisory lock and seeds only the synthetic offline catalog. The Compose DB user is scoped to this dedicated assessment database.

For pre-edge rate and connection checks, run the isolated [ingress fixture](FINAL_HOSTED_ACCEPTANCE_PLAN.md#local-ingress-fixture). Use a disposable project. Require the documented expected outcomes before creating the tunnel route.

## Publish operator-only staging after separate authorization

Create the Cloudflare Access application first for the exact hostname and approved operator email only. Use email one-time PIN with a short session and no bypass rule. Create a remotely managed named tunnel and a protected route to `http://proxy:8080`. Enable **Protect with Access** using the exact team and application audience. Confirm the saved route has `originRequest.access.required=true`, the intended `teamName`, and the intended `audTag`. Keep other hostnames unrouted. Publish only the approved DNS record when authorized. API responses must bypass any account or zone cache overrides. [Cloudflare origin parameters](https://developers.cloudflare.com/tunnel/reference/origin-parameters/) · [Identity-gated edge](https://developers.cloudflare.com/reference-architecture/design-guides/identity-gated-edge/)

Place the token in `tunnel-token` without displaying it. Make the secret readable only as needed by the connector container. With file-backed Docker Compose secrets, verify this on Docker Desktop without printing contents. If mode 0600 prevents the connector from reading the mounted file, run the connector with the numeric owner UID of the private local file using a local Compose override. Keep the token out of the environment and command line. Start and inspect the approved connector:

~~~sh
dc --profile edge config --quiet
dc --profile edge up -d --no-build tunnel
dc --profile edge ps
~~~

Use clean desktop Chrome and the operator PIN for the [hosted checks](FINAL_HOSTED_ACCEPTANCE_PLAN.md). Separately verify denied access without Edge admission, and denied app admission without the app code. Never save cookies, token values, or unsanitized request traces.

## Availability, rollback, and shutdown

Record the approved start and end in Central time, expected load, owner and backup operator. Keep the host on power and preferably wired internet. Verify Docker and the connector recover after an ordinary service restart. A Mac reboot or logged-out Docker Desktop can require operator intervention. Monitor health, upstream error and limit response counts, and ledger usage during any authorized hosting window.

To revoke access immediately, run `dc --profile edge stop tunnel`. Revoke the Access session or route as separately authorized. Disable paid settings and remove the provider key if a later window enabled them. Stop app and DB with `dc stop proxy app db`. Preserve the database volume, receipts, ledger, and image evidence. Never use `down -v`. Restore only a reviewed image whose migration manifest matches the retained DB. If the first deployment fails or schema compatibility is uncertain, leave the route closed and retain evidence for a reviewed forward fix.
