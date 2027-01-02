# Run Nowledge Mem in Docker

The official headless image at `docker.io/nowledgelabs/mem` runs the full Nowledge
Mem server: REST API, MCP, and the web UI at `/app`. The container ships the
**same** PyArmor-protected Python bundle as the desktop release, runs as a
non-root user, and writes only into three directories you own.

It is **headless** by design. There is no GTK, no WebKit, no Tauri. If you want
the desktop app, install the `.deb` or `.AppImage` from the release page
instead.

> **For your agent.** Drop this URL into Claude / Codex / Cursor / any agent and
> it will know how to install, monitor, and upgrade your Mem server on its own
> (destructive operations stay with you):
>
> `https://raw.githubusercontent.com/nowledge-co/community/main/skills/nowledge-mem-docker/SKILL.md`
>
> (Raw file URL — curl returns the markdown directly. The browsable version
> is at `github.com/nowledge-co/community/blob/main/skills/nowledge-mem-docker/SKILL.md`.)

---

## Where your data lives

Three local directories, side by side with `compose.yaml`. **You own them.**
Standard tools (`rsync`, `restic`, `borg`, ZFS snapshots, `tar`, `du`) work
directly — no docker volume idioms to learn, no `docker volume inspect` to
chase mount points through.

| Directory | Tier | What lives here | Lose it = |
|---|---|---|---|
| `./data`   | **Irreplaceable** | KuzuDB graph (`NowledgeGraph/nowledge_graph_v2.db/`), content store, persisted thread/source/artifact payloads | data loss; restore from backup |
| `./config` | **Valuable**      | `app-settings.json`, `plugins.json`, `remote-access.json` (the API key), `license.json`, OAuth tokens, remote-LLM creds, agent state, scheduler state | re-activate license, re-sign-in, re-paste API keys |
| `./cache`  | **Rebuildable**   | `huggingface/` (LLM/embedding weights), `embeddings/` (FastEmbed ONNX), LanceDB search projection | one-time slow first search (re-download) |

Back up `./data` and `./config`. `./cache` is convenience storage; safe to
wipe. The image upgrade contract — `./nmemctl upgrade <version>` — leaves
all three dirs intact.

### The three contracts that make this work — and that we will not break

1. **UID 10001 is forever.** The container runs as `uid=10001 gid=10001`.
   Files in `./data`, `./config`, `./cache` are owned by 10001:10001.
   `./nmemctl up` handles chown for you on first run via a one-shot helper
   container — you never type `chown` or `sudo`. Every future release of
   this image will keep the same UID; if a new image ever fails with
   permission errors on your existing data, that is a regression — file an
   issue.
2. **The three in-container mount paths are part of the public API.**
   `/var/lib/nowledge-mem`, `/etc/nowledge-mem`, `/var/cache/nowledge-mem`
   will not move; nor will the `XDG_*` env vars inside the image. You can
   bind these to wherever you want on the host (the default is the three
   sibling dirs).
3. **Your device identity lives in `./config/co.nowledge.mem.desktop/machine_id`.**
   A UUID seed (auto-generated on first start) is what the license backend
   sees as your device. So:
   - `./nmemctl down && ./nmemctl up` → same device, license stays activated.
   - `./nmemctl upgrade <version>` → same device, license stays activated.
   - `./nmemctl wipe` → device gone, equivalent to a fresh install.
   - `./nmemctl export` (and `import` on another host) → `machine_id` is
     deliberately excluded; destination gets a fresh device identity.
     License re-activates on first launch (consumes one seat).
   - `rsync ./data ./config ./cache another-host:./` → device follows the
     copy; old and new will collide on license. Retire one.
   - Fleet operators: override with `NOWLEDGE_DEVICE_FINGERPRINT=<value>`
     env for centralized identity (e.g. derived from a secret manager).

### SELinux operators (RHEL / Fedora / Rocky)

Append `:Z` to each bind in `compose.yaml` so SELinux relabels the host
directories for container access:

```yaml
volumes:
  - ./data:/var/lib/nowledge-mem:Z
  - ./config:/etc/nowledge-mem:Z
  - ./cache:/var/cache/nowledge-mem:Z
```

This is opt-in because `:Z` is destructive on first apply (recursive
relabel) and a no-op (or worse, an error) on systems without SELinux. Set
it once if you see "permission denied" inside the container despite
ownership being correct.

### Air-gapped / pre-baked models

If your deployment has no internet access, pre-populate `./cache` once on
a connected machine, then move:

```bash
# On a connected machine:
./nmemctl up
# Trigger a search so embedding weights download into ./cache:
docker compose exec -T mem curl -s -H "Authorization: Bearer $(./nmemctl key)" \
  "http://127.0.0.1:14242/memories/search?q=warmup&limit=1" >/dev/null
./nmemctl down

# Move ./cache to the air-gapped machine — standard tooling:
rsync -av ./cache/ air-gapped-host:~/community/docker/cache/

# On the air-gapped machine:
./nmemctl up
```

The cache layout is identical across hosts of the same arch; there's nothing
machine-specific in there.

---

## Quick start (one command)

```bash
./nmemctl up
```

That brings the stack up, waits for `/livez`, prints the Access Anywhere API
key, shows your license tier, and tells you the URL to open.

If you have a license code:

```bash
./nmemctl license activate <BASE64-LICENSE-CODE>
```

`nmemctl` is the lifecycle controller for this deploy. Run `./nmemctl help`
for the full command set (up / down / restart / status / logs / version /
key / license / upgrade / wipe).

The default `compose.yaml` exposes the server on `0.0.0.0:14242`. To put TLS
in front, overlay `compose.tls.yaml` and Caddy will obtain a Let's Encrypt
certificate for you.

### Or do it by hand

```bash
docker compose up -d
docker compose logs -f mem                                    # wait for "Application startup complete"
./nmemctl key                                                 # show the API key
docker compose exec -T mem nmem license status                # license tier
docker compose exec -T mem nmem license activate <CODE>       # optional

# macOS:   open http://localhost:14242/app
# Linux:   xdg-open http://localhost:14242/app
# Windows: start http://localhost:14242/app
```

The interactive terminal UI is bundled too:

    docker compose exec -it mem nmem tui      # Settings and Access Anywhere status

---

## TLS (Let's Encrypt) via Caddy sidecar

```bash
export NOWLEDGE_DOMAIN=mem.example.com
export NOWLEDGE_LE_EMAIL=you@example.com

docker compose -f compose.yaml -f compose.tls.yaml up -d
```

You need:

- A DNS A/AAAA record for `NOWLEDGE_DOMAIN` pointing at this host.
- Ports `80` and `443` open to the internet (Let's Encrypt HTTP-01 challenge).
- Docker Compose **v2.24.4 or newer**. The overlay uses the `!override`
  merge tag to rebind the upstream port; this tag (and the related
  `!reset`) only became reliable in 2.24.4. Earlier 2.24.x versions
  either fail to parse the file or silently drop the rebind.

The mem container is rebound to `127.0.0.1` so the only reachable surface is
Caddy.

---

## Access Anywhere (Cloudflare Tunnel) is turnkey

The CPU, CUDA and Vulkan images bundle `cloudflared`. The tunnel is off by default. Let Mem manage the connector.
An independently run tunnel is [unsupported for native Remote MCP OAuth](https://github.com/nowledge-co/community/issues/1327#issuecomment-8058289626).

A browser or desktop app connected to the Docker server is a remote client, even when reached through an SSH port forward. It shows the connection URL and key rather than privileged tunnel controls.

### Configure a Cloudflare Account hostname on headless Docker

On `0.10.143-vulkan`, neither the TUI nor the CLI can save Account settings.
Upgrade to a build with `nmem remote-access configure`. The command was
[verified on stable `0.10.147-vulkan`](https://github.com/nowledge-co/community/issues/1327#issuecomment-8261764600).
In that build, **Settings → Access Anywhere** still only shows status.

In Cloudflare, route a public hostname on your named tunnel to
`http://127.0.0.1:14242` inside the container. Replace `https://mem.example.com`
below with the matching public HTTPS origin, without a path. Store the tunnel
token in a protected file on the Docker host. The shell passes it to the CLI
through standard input. No token environment variable or manual edit to
`remote-access.json` is needed.

Run these commands from the Compose directory with the same local credentials.
Stopping first disconnects active clients and prevents automatic recovery
while you replace the saved Account URL and token. Continue only if each
command succeeds.

```bash
docker compose exec -T mem nmem --api-url http://127.0.0.1:14242 remote-access stop &&
docker compose exec -T mem nmem --api-url http://127.0.0.1:14242 remote-access configure \
  --public-url https://mem.example.com --token-stdin < /run/secrets/cloudflared_token &&
docker compose exec -T mem nmem --api-url http://127.0.0.1:14242 remote-access status
```

Check for Account mode, the expected URL and a stopped tunnel. To stay
offline, stop here. When ready to expose Mem, start the bundled connector.

```bash
docker compose exec -T mem nmem --api-url http://127.0.0.1:14242 remote-access start
docker compose exec -T mem nmem --api-url http://127.0.0.1:14242 remote-access status
```

For native Remote MCP OAuth, confirm the tunnel is running at the expected
HTTPS origin and review the intended access scope before pairing. Keep the
returned browser link private.

```bash
docker compose exec -T mem nmem --api-url http://127.0.0.1:14242 remote-access pair-mcp
```

### Older images and Dots pairing

**Docker 0.10.125:** the host-side `nmem tui` does not offer named tunnel configuration, and `nmem remote-access` provides status, start, and stop only. To configure a named tunnel without rotating an existing Mem API key, follow the [maintainer's container-loopback workflow](https://github.com/nowledge-co/community/issues/1104#issuecomment-7256044442): create the tunnel and public hostname in Cloudflare, configure its HTTPS origin and token from inside the container, then start it with `nmem remote-access start`. The issue reporter confirmed the tunnel running on ARM64.

Dots browser pairing is a separate step. The [host-side pairing workflow](https://github.com/nowledge-co/community/issues/1104#issuecomment-7268787022) uses container loopback to generate a pairing URL, which must be opened in the same browser profile as Dots. The issue does not yet confirm successful pairing.

Earlier images did not bundle `cloudflared` and asked you to run a sidecar. That step is gone.

---

## Authentication — the full picture

Licensing and API authentication serve different purposes:

- **A license** (`license.json`) — a Mem Vault license unlocks unlimited
  memories. The [Free plan](https://mem.nowledge.co/pricing) includes up to
  50 memories. License information persists in `./config/`.
- **An API key** (`remote-access.json`) — bearer-token auth on every non-public
  endpoint. The web UI uses the same key.

### Where is my API key? (read this first)

The image generates an API key on first start. Four ways to retrieve or
rotate it — pick whichever fits how you got here:

```bash
# 1. You ran ./nmemctl up and missed the output — re-print everything:
./nmemctl status                          # key, license, URL, health

# 2. You just want the key by itself:
./nmemctl key                             # prints the current key

# 3. You want to skim the first-run banner from logs:
./nmemctl logs | grep -A 1 "API Key"

# 4. Rotate the key (the old one stops working immediately):
./nmemctl key --rotate
```

The key is stored at `./config/co.nowledge.mem.desktop/remote-access.json`
on the host (`/etc/nowledge-mem/co.nowledge.mem.desktop/remote-access.json`
inside the container); it survives `docker compose pull && up -d` upgrades.
**Backing up `./config` backs up the key.**

#### One-click installs (NAS app stores) — no terminal needed

All four methods above need a shell. A user who installed from a NAS app
store (Synology, QNAP, Unraid, etc.) with one click may not have one. For that
case set **`NOWLEDGE_NAS_BOOTSTRAP: "1"`** in the compose `environment` block
(it ships commented out, default OFF). Then on first run the user opens the web
UI from a browser on the same network and the very first screen, **"Set up this
device"**, shows the access key for them to copy directly. No terminal, no
`docker exec`.

This is hardened and deliberately narrow:

- **Opt-in only** — nothing changes unless you set the variable.
- **One-time** — the window closes for good the moment the key is first used
  (the user has clearly received it), reverting to terminal/loopback only.
- **Refuses the tunnel/gateway** — a request arriving over the Access Anywhere
  tunnel or the `/remote-api` gateway is always rejected.
- **LAN-checked** — the reveal is allowed only from a private/LAN address. The
  check is peer-first: the real TCP peer must be private. A forwarded address
  (`X-Forwarded-For` / `X-Real-IP`) is consulted only when the peer is already a
  trusted private proxy, so a public visitor cannot spoof a LAN header to get in.

One honest caveat: whether the server sees a visitor's real address depends on
your Docker networking. On a standard Linux bridge (most NAS boxes) the real
client IP is preserved, so the gate does reject public visitors — but some
setups present the bridge gateway instead, where a LAN client and an outside one
can't be told apart. Because you can't always be sure which you have, treat this
as **trusted-LAN only** — **do not** enable it on an instance whose port is
exposed directly to the public internet. There, retrieve the key with
`./nmemctl key` or read `remote-access.json` instead.

If you rotate the key, every existing client (web UI, MCP clients, the
`nmem` CLI on remote machines) needs the new value pasted in.

### What's exempt from auth

Anyone on the LAN can hit these without a key (by design — they're for
probes, sign-in, and serving static assets):

- `GET /livez` — orchestrator liveness; no DB touch
- `GET /health` — public status-only liveness response
- `GET /health/details` — detailed readiness, version, and build information;
  requires the API key except for the server's loopback path
- `GET /capabilities` — feature flags (for the web/MCP client to adapt UI)
- `GET /app` + `/app/assets/*` — the SPA itself

Everything else requires `Authorization: Bearer <key>` or `X-NMEM-API-Key: <key>`.
Requests from `127.0.0.1` inside the container (e.g. the Docker `HEALTHCHECK`)
skip auth by default.

### Where the key lives

```text
./config/co.nowledge.mem.desktop/remote-access.json   (on the host)
/etc/nowledge-mem/co.nowledge.mem.desktop/remote-access.json   (inside the container)
                  ^                       ^
                  app namespace           mode 0600, owner 10001:10001
```

This file is generated on first start. Backing up `./config` backs up the key.

### Common operations

```bash
# Show the current key
./nmemctl key

# Rotate (invalidates the old value immediately; re-paste in clients)
./nmemctl key --rotate

# Pre-seed a known key (useful for fleets managed by a secret manager).
# Write the file before first `./nmemctl up`:
mkdir -p ./config/co.nowledge.mem.desktop
cat > ./config/co.nowledge.mem.desktop/remote-access.json <<EOF
{"api_key":"<your-key>","require_auth_loopback":false,"created_at":"$(date -Iseconds)"}
EOF
chmod 0600 ./config/co.nowledge.mem.desktop/remote-access.json
# `./nmemctl up` will chown ./config to 10001:10001 on first run.
```

### Rate-limit recovery

After **8 invalid-auth attempts within a 5-minute window** from the same
client IP, the server blocks that IP for **10 minutes**. If you locked
yourself out during testing:

```bash
docker compose restart mem        # clears the in-memory rate-limit window
```

The block is per-client-IP, not per-key — rotating the key won't unblock you.

### If a key leaks

1. `./nmemctl key --rotate` — issue a new value.
2. Audit `docker compose logs mem` for `HTTP_REQUEST_SUMMARY` lines with
   unfamiliar `client_ip` values around the time of the leak.
3. If the leak is severe, also rotate any provider keys you stored via the
   web UI (remote-LLM creds, OAuth tokens, Cloudflare tunnel cert).

### Locking down to LAN only

The image listens on `0.0.0.0:14242` so it's reachable from your network.
If you want to restrict reachability to a specific subnet:

```yaml
services:
  mem:
    environment:
      # CIDR allowlist; comma-separated. Default = no allowlist (auth-only).
      NOWLEDGE_IP_ALLOWLIST: "10.0.0.0/24,192.168.1.0/24"
```

Or front the container with a reverse proxy (Caddy in `compose.tls.yaml`,
nginx, Traefik, …) and bind the upstream to `127.0.0.1`. The TLS overlay we
ship already does this and sets the proxy upload ceiling from
`NOWLEDGE_MAX_REQUEST_BODY_SIZE` (default **2048MB**), matching the Rust server.
If you bring your own reverse proxy, configure the same or higher request-body
limit (for example nginx `client_max_body_size 2048m;`, or the Traefik
equivalent) or large ChatGPT / Alma / ChatWise backup uploads can fail with HTTP
413 before Mem sees the request. If the Mem app log itself records 413, raise
`NOWLEDGE_MAX_REQUEST_BODY_SIZE` and make sure the container memory limit leaves
enough headroom for that upload.

---

## Verify the image was built by Nowledge Labs

Every published manifest is signed via Sigstore keyless signing. There are no
public keys to download or rotate — verification uses the GitHub Actions OIDC
identity that produced the build.

```bash
cosign verify docker.io/nowledgelabs/mem:latest \
  --certificate-identity-regexp='https://github.com/nowledge-co/mem/.github/workflows/release-docker.yml@.*' \
  --certificate-oidc-issuer='https://token.actions.githubusercontent.com'
```

A passing run prints the certificate chain that bound the signature to the
release-docker workflow at a specific commit. A failing run means the image
you pulled was not produced by our pipeline.

`cosign` install: <https://docs.sigstore.dev/cosign/installation/>.

To confirm exactly which commit a running container was built from:

    docker compose exec -T mem nmem-server --build-info     # version + build sha
    curl -s http://127.0.0.1:14242/health/details | jq '.build_sha'  # same sha over HTTP

See `docs/implementation/BUILD_PROVENANCE_AND_CACHE_INTEGRITY.md` for the `nmem-build-sha:` stamp contract.

---

## Architecture support

The image ships a multi-arch manifest for **`linux/amd64`** and
**`linux/arm64`**. Docker pulls the matching variant automatically.

- **`amd64` — primary supported target.** Every release runs the full
  ingest/agent/search loop on amd64 before tagging.
- **`arm64` — experimental.** The build succeeds and all native
  dependency wheels (Kuzu/ladybug, ONNX, tokenizers, BGE-m3) exist for
  arm64, but we don't yet routinely exercise full agent flows on this
  arch. Expected hosts: Ampere/Graviton VPS, Apple Silicon under
  Docker Desktop, Raspberry Pi 5 with 8 GiB RAM. If you hit
  arch-specific behaviour, please file an issue with `arch: arm64`
  in the body so we can fold it into the supported set.

If you need a specific arch, pin it explicitly:

```bash
docker pull --platform linux/amd64 docker.io/nowledgelabs/mem:latest
```

---

## GPU acceleration (optional `:cuda` image)

The default `nowledgelabs/mem:<version>` tag is CPU-only and runs anywhere.
For NVIDIA hosts there is a separate GPU build:

    docker run --gpus all -p 14242:14242 \
      -v ./data:/var/lib/nowledge-mem \
      -v ./config:/etc/nowledge-mem \
      -v ./cache:/var/cache/nowledge-mem \
      docker.io/nowledgelabs/mem:<version>-cuda

- **`linux/amd64` only.** The `:cuda` tag is single-arch; there is no arm64 CUDA variant. The base is the official `nvidia/cuda` runtime image, and the server is compiled with the `cuda` cargo feature.
- **Requires the NVIDIA Container Toolkit on the host** so Docker can pass the GPU through with `--gpus all`. Without it the container still starts but runs on CPU.
- **You still supply the GGUF model.** The image bundles the local-embedding runtime (GPU-accelerated), not a model file. Point it at your model the same way as the CPU image; with no local model and no remote embedding configured, embeddings fall back to hash mode (see "Embedding status and search quality" below).
- **The default `:<version>` tag stays CPU.** Use the GPU tag only when you have an NVIDIA GPU to give it.

To pin the GPU image in compose, set `NMEM_IMAGE_TAG=<version>-cuda` in `.env` and add the GPU device reservation (or the `--gpus all` equivalent) to the `mem` service. The updater uses the variant already running on that service. For a Compose overlay that appends the variant, keep the overlay inside the mounted Compose project directory so the updater can render it before stopping Mem.

---

## Day-2 operations

### Backup and migration

Two layers, pick the one that matches your move:

**Volume-level snapshot** — exact same image version on both ends. Fastest
restore; carries everything bit-for-bit except the device identity.

```bash
./nmemctl export                              # stop, tar ./data ./config ./cache, restart
./nmemctl export --no-cache --out ~/backup.tar.gz   # skip cache for smaller archive
./nmemctl import ~/backup.tar.gz              # restore on a new host
./nmemctl import ~/backup.tar.gz --force      # overwrite an existing deploy
```

`export` stops the container (Kuzu must be at rest to snapshot cleanly),
tars the three bind-mount directories into a single `.tar.gz` with a
manifest, and restarts. Default filename is
`mem-export-<host>-<timestamp>.tar.gz` in the current directory.

**Application-level dump** — cross-version moves, or migrating from a
desktop / `.deb` install into Docker. Uses the same portable JSONL format
the desktop app uses for "Export to file":

```bash
./nmemctl backup-app                          # produces mem-app-export-<host>-<ts>.zip
./nmemctl backup-app --out ~/mem-app.zip      # explicit destination
./nmemctl restore-app ~/mem-app.zip           # imports memories into the running container
```

`backup-app` runs `nmem export` inside the container and stages the zip
out via `./cache` (no `docker cp` involved). `restore-app` stages a zip
in via `./cache` and runs `nmem import` inside. Both leave the container
running.

**What carries across, what doesn't (volume-level export):**

| Thing | Carries? | Notes |
|---|---|---|
| Graph DB (memories, threads, sources) | yes | Same image version on both ends. |
| Search index | yes | |
| License activation | yes | But the app may prompt for re-activation on first launch (uses one seat). |
| API key | yes | Clients keep working at the new host without re-auth. |
| Agent state (feed, scheduler) | yes | |
| Cached embeddings | yes by default | `--no-cache` to skip; first launch re-downloads. |
| `machine_id` (device identity) | **no — by design** | Destination gets a fresh ID. |

Volume-level export requires **the same image version** on both ends, or
destination strictly newer (migrations run forward on first boot; the
backend refuses to open a DB written by a newer version). For cross-version
moves, or moving from a `.deb`/desktop install into Docker, use
`backup-app` / `restore-app` instead — they carry memories/threads/sources/
artifacts/labels in a portable format that's version-independent within
supported migration ranges.

After a successful migration, retire the source server. Running both
side-by-side diverges state and double-bills your license seats.

**Standard backup tools work too.** Because the data lives in plain host
directories, `rsync`, `restic`, `borg`, ZFS/Btrfs snapshots, and `tar`
all work directly. Stop the container first (`./nmemctl down`) for a
guaranteed-consistent snapshot, then `./nmemctl up` afterward.

### Upgrade

Two independent things you might want to upgrade:

```bash
./nmemctl upgrade 0.9.18                  # the docker image: pull, bump .env, recreate
./nmemctl self-update                     # the controller + compose stack files themselves
./nmemctl self-update --check             # see what would change without applying
```

`upgrade` and `self-update` are deliberately separate. `upgrade` is a runtime
decision (move to a new server version, may run DB migrations). `self-update`
is purely about the operator tooling sitting next to the container — the
controller script, compose files, Caddyfile. You can do them in any order.

`self-update` auto-detects a git checkout and defers to `git pull` when
`community/` is a git repo. On a curl-pulled standalone install it fetches
files from `raw.githubusercontent.com/nowledge-co/community/main/docker/`,
diffs them against local, and prompts before overwriting anything. Backups
are left as `<file>.bak.<timestamp>`.

`upgrade` refuses pre-release tags (`0.9.18-rc1`, etc.) by default — set
`NMEM_ALLOW_PRERELEASE=1` to override when you're testing a release candidate.

`upgrade` writes the target tag to `.env` (`NMEM_IMAGE_TAG=X.Y.Z`, mode 0600).
`compose.yaml` reads that env var as `${NMEM_IMAGE_TAG:-latest}`. Fresh installs
start on the current stable image; after an upgrade, the `.env` value pins the
selected version, so future `up`/`restart` invocations stay there without
touching `compose.yaml`. The `latest` fallback only applies before a version is
pinned; `self-update` may refresh the compose file, but `.env` always wins.

The backend runs schema migrations on startup. There is **no downgrade path**;
once a newer image has opened the database, an older image will refuse to.
Skipping versions (0.9.16 → 0.9.18 without 0.9.17) **is supported** — schema
migrations run forward in order on the new image's first boot.

### Click-to-update from the web UI (optional)

If you'd rather not SSH every time a new release lands, opt in to the
auto-update sidecar:

```bash
./nmemctl auto-update enable
```

That generates a per-deploy random token (mode 0600 in `.env`), sets
`NOWLEDGE_ADMIN_REMOTE_OPS=1`, adds the `compose.updater.yaml` overlay to
the persisted stack, and brings the stack back up with a small
`nowledgelabs/mem-updater` sidecar attached. From then on, the Settings →
Server card in the web UI surfaces "Update available" when a newer image
lands on Docker Hub, with a Download button (background pull, no downtime)
and an Install button (≈30 s downtime, takes a pre-stop snapshot to
`./cache/_pre-upgrade-<timestamp>.<id>.tar.gz`).

```bash
./nmemctl auto-update status              # current state, last pull, retained snapshots
./nmemctl auto-update rotate              # rotate the updater token
./nmemctl auto-update upgrade             # bump the updater image itself
./nmemctl auto-update disable             # remove the sidecar; keep snapshots
```

**Trust model worth reading before you enable.** The sidecar mounts
`/var/run/docker.sock` — that's why it's opt-in. Docker socket access
is host-root-equivalent for that container. The sidecar is **not exposed
beyond the compose-internal network**, runs a small shell HTTP handler
whose code you can read at `community/docker/updater/`
(`server.sh` ~ 400 lines incl. comments, plus a ~50-line scheduler and
entrypoint), and only accepts requests bearing the per-deploy token.
The mem container itself does **not** mount docker.sock; only the
sidecar does.

#### Host-networked Mem deployments

The default updater URL, `http://updater:8080`, intentionally uses Docker DNS
inside the Compose network. If you run the `mem` service with
`network_mode: host` — for example because the server must reach a host-local
inference endpoint — that DNS name is not available from the Mem process.

Do **not** fix that by putting the updater sidecar in host networking or by
publishing it on `0.0.0.0`. The updater mounts `/var/run/docker.sock`, so its
HTTP listener must not be reachable from the LAN or internet. Keep the updater
on the Compose network and publish it only to host loopback:

```yaml
# compose.host-network.local.yaml
services:
  mem:
    network_mode: host
    ports: !reset []
```

```bash
NOWLEDGE_COMPOSE_PROJECT_DIR="$PWD" \
  docker compose -f compose.yaml \
    -f compose.host-network.local.yaml \
    -f compose.updater.yaml \
    -f compose.updater.loopback.yaml up -d
```

`compose.updater.loopback.yaml` rewrites the Mem backend's updater URL to
`http://127.0.0.1:${NOWLEDGE_UPDATER_LOOPBACK_PORT:-18080}` and publishes the
sidecar as `127.0.0.1:${NOWLEDGE_UPDATER_LOOPBACK_PORT:-18080}:8080`. If that
host port conflicts with another local service, set
`NOWLEDGE_UPDATER_LOOPBACK_PORT` to another loopback-only port and reuse the
same value for every Compose invocation.

If you also use `nmemctl`'s persisted overlay state, keep all required overlays
in `.nmemctl-state` so future `./nmemctl up`, `restart`, and auto-update
commands do not silently drop the host-network or loopback binding:

```text
NMEM_STATE_OVERLAYS="-f compose.host-network.local.yaml -f compose.updater.yaml -f compose.updater.loopback.yaml"
```

Pair this with the new `/admin/upgrade/*` endpoints on the Mem backend:

| Endpoint | Behavior |
|---|---|
| `GET /admin/upgrade/check` | Aggregated state (current/latest/pulled/sidecar-reachable). UI polls every 120 min. |
| `POST /admin/upgrade/download` | Pre-pull a target tag (background, idempotent). |
| `POST /admin/upgrade/install` | Type-to-confirm, snapshot, recreate, wait for `/livez`. |

**Remote install opt-in.** A leaked API key is enough authority for most
Mem API calls, so `/admin/upgrade/download` and `/admin/upgrade/install`
stay loopback-only until `NOWLEDGE_ADMIN_REMOTE_OPS=1` is set. The
`auto-update enable` command sets that flag because browser-triggered
install is the whole point of opting in. Keep this on trusted networks
only. `/admin/upgrade/check` remains read-only and can run without the flag.

**Recovery from a bad upgrade.** Every Install takes a volume-level
snapshot of `./data` and `./config` (excludes `./cache`) before the
recreate. The snapshot is a `.tar.gz` written to `./cache/` on the
host (NOT an `nmem` application export — different format from
`backup-app`). If the new image's `/livez` doesn't go green within
180s, the UI surfaces the snapshot path. SSH and restore using
`./nmemctl import` (the volume-level matching verb for the
volume-level snapshot):

```bash
# Roll back the image first (so the migration order matches):
./nmemctl upgrade 0.9.3    # whatever version you were on
# Then restore the bind-mount directories from the snapshot:
./nmemctl import ./cache/_pre-upgrade-<timestamp>.<id>.tar.gz --force
```

Snapshots rotate automatically after each pre-upgrade snapshot is written:
the last 3 are kept; older archives are deleted before the recreate. Override
with `NOWLEDGE_SNAPSHOT_RETAIN`.

### Factory reset

```bash
./nmemctl wipe                            # type WIPE to confirm
```

Stops the container, removes the contents of `./data`, `./config`, and
`./cache` via a one-shot helper container (so you don't need `sudo` to
remove files owned by UID 10001), then brings the stack back up fresh
and prints a new API key. The ceremony is intentional — every prior
memory, thread, source, license activation, and device identity is gone
after this.

### Logs

The image emits structured JSON to stdout. The compose file already configures
rotation (`max-size: 10m`, `max-file: 5`). To follow:

```bash
./nmemctl logs -f                         # tail -f, pass-through to compose
```

### Health probes

- `GET /livez` — process is up. Use this for orchestrator liveness restarts.
- `GET /health` — public status-only liveness response. Use `/livez` for
  orchestrator probes and `/health/details` for detailed readiness diagnostics.

If automatic graph recovery cannot finish, the server stays up instead of
restarting in a loop: `/livez` stays green, `/health` reports
`"status": "recovery_required"`, and the web UI explains the next step. From
nmemctl 2.5.0, `./nmemctl status`, `up`, `restart`, and `upgrade` still print
the usual `ready in` line but then exit with status `3` in this state, so a
script can tell "up but needs recovery" apart from "ready" (`0`) and from a
failed start (`1`).

### Embedding status and search quality

A bare container with no local model and no remote embedding configured runs in hash-fallback mode: keyword/FTS search works, but semantic search quality is degraded. `/health/details` reports this explicitly:

    curl -s http://127.0.0.1:14242/health/details | jq '.embedding'
    # { "mode": "remote" | "local-gguf" | "local-hash-fallback",
    #   "degraded": true | false }

- `remote`: embeddings come from a configured remote/managed provider.
- `local-gguf`: a local GGUF embedding model is loaded (CPU, or GPU on the `:cuda` image).
- `local-hash-fallback`: no real embedder available; `degraded: true`. Search falls back to FTS. Configure a remote embedding provider or supply a local GGUF model to get full semantic search.

### Reindex lifecycle (no blocking rebuild on boot)

When the embedding identity changes (new model, new dimension), the server no longer blocks startup on a full reindex. It boots immediately and serves search in an FTS-degraded mode while the semantic index is stale. It surfaces `reindex_needed`:

- `GET /models/bge-m3/status` (the desktop/web titlebar banner reads this), and
- `GET /health/details` under the embedding block.

You trigger the rebuild yourself when ready:

    curl -s -X POST -H "Authorization: Bearer $(./nmemctl key)" \
      http://127.0.0.1:14242/search-index/reindex

The rebuild runs asynchronously with progress; search keeps serving (FTS-degraded) throughout. A stale or dimension-mismatched index fails soft to FTS; it no longer returns a 500.

To restore the old eager behavior (rebuild during boot), set:

    environment:
      NMEM_BOOT_AUTO_REINDEX: "1"

### Background intelligence throughput

Background intelligence has two kinds of work, paced differently:

- **Reactive / user work** — everything a saved or imported thread triggers
  (thread analysis, memory creation, knowledge-graph extraction, Working Memory
  refresh, follow-up review). This is **never** throttled by a task-count cap; it
  runs as fast as your model, provider, and database allow, bounded only by your
  hourly AI token budget and the provider rate-limit backoff. So a freshly saved
  conversation is processed promptly.
- **Periodic maintenance** — the scheduled scouts (insights, crystallization,
  decay, community/label upkeep) that run every few days. These are gently paced
  at a small number of runs per hour so they never dominate the box.

You normally do not need to tune anything. A `wait_reason=task_rate` line in the
logs only ever refers to that periodic-maintenance pacing, not to your saves. If
you run a busy server and want the periodic maintenance to run more aggressively,
raise or remove the cap:

    environment:
      NMEM_MAX_TASKS_PER_HOUR: "60"   # a number, or "0"/"unlimited" to disable pacing

Setting the in-app hourly AI limit to "unlimited" also disables this pacing.
Either way, your total AI usage stays bounded by the hourly/daily token budget,
so removing the count cap does not raise your spend ceiling.

### Memory and recovery

The server uses KuzuDB for the graph, and KuzuDB has a per-process buffer
pool. The pool is sized at startup from a heuristic over the current DB
size and grown automatically as the data scales. Two things to know:

**Sizing your container.** The compose default (`mem_limit: 4g`) is sized
for a small-to-medium personal graph. As your data grows, lift the
container:

| DB size (steady state) | Recommended `mem_limit` |
|---|---|
| < 200 MB | 2 GB |
| < 1 GB | **4 GB** (the compose default) |
| 1 – 4 GB | 8 GB |
| 4 – 16 GB | 16 GB |
| > 16 GB | host-specific; pin `NOWLEDGE_KUZU_BUFFER_POOL_SIZE` explicitly |

A rough rule: the Kuzu pool wants ~25% of the container budget; the
embedding model wants ~1.4 GB; Python + uvicorn want ~500 MB; and you
want ~25% headroom for OS page cache and ingestion temp buffers.

**If a large upload fails with a 500 and the next few reads also 500**,
you've hit a buffer-pool exhaustion (`docker compose logs mem | grep
"Buffer manager exception"` confirms). Today's recovery:

```bash
docker compose restart mem
# Then verify the new floor:
curl -s http://127.0.0.1:14242/health/details \
  | jq '{
      pool:  .buffer_pool_current_mb,
      floor: .buffer_pool_auto_floor_mb,
      cap:   .buffer_pool_auto_cap_mb,
      need_restart: .buffer_pool_restart_required
    }'
```

The image self-escalates the floor on exhaustion and the next restart
picks up the new value, so a single restart is normally enough. If
exhaustion keeps recurring, your container's `mem_limit` is too low for
your dataset — bump it per the table above and recreate the stack.

**Power-user knobs:**

- `NOWLEDGE_KUZU_BUFFER_POOL_SIZE` — pin the pool to a fixed size
  (e.g. `1GB`, `512MB`). Disables both the heuristic and auto-escalation.
  Use when you want deterministic capacity planning at scale.
- `NOWLEDGE_KUZU_BUFFER_POOL_FLOOR_MB` — override the auto-mode floor.
  Headless containers default to **256 MB** so a fresh deploy can absorb
  a first-day ingest workload. Set to `0` to opt out on tight-memory
  hosts (e.g. 1 GiB VPS); set higher on bulk-ingest hosts.
- `NOWLEDGE_AGENT_MAX_CONCURRENT` — per-agent-type concurrency cap.
  Default **1** on headless, 2 on desktop. Raise to 2 on an 8 GiB
  container, 3+ on a 16 GiB container. Above this cap the server
  returns `AgentBusy` immediately rather than queueing — the browser
  shows "agent is busy, try again in a few seconds" instead of
  silently double-booking memory and OOM-killing the container.

**Give the server time to stop.** On `SIGTERM` the server finishes
in-flight work and writes a final graph checkpoint. Docker's default is
to kill a container 10 seconds after `SIGTERM`, which can interrupt that
checkpoint, and the next start then has to recover the graph. The
reference compose sets `stop_grace_period: 60s`, and `nmemctl` passes
`-t 60` to every stop, restart and recreate. If you run the image some
other way, do the same: `docker run --stop-timeout 60 ...`,
`docker stop -t 60 nowledge-mem`, or the equivalent stop timeout setting
on your NAS or orchestrator. If you raise
`NMEM_GRACEFUL_SHUTDOWN_TIMEOUT_SECONDS` above its 20-second default,
raise the grace period by the same amount.

**Container memory cap is now cgroup-aware.** Earlier builds would
size Kuzu's auto-cap from the *host's* RAM, ignoring your
`mem_limit`. Starting 0.8.4 the auto-cap clamps to the cgroup
`memory.max` (or v1 equivalent), so Mem cannot grow its graph memory
past what Docker has actually given the container. No action needed
— this just means `mem_limit: 4g` is honoured the way you'd expect.

---

## Secrets

If you'd rather not store the license inside `./config/`, mount it as
a Docker secret instead. The path inside the container is unchanged:

```yaml
services:
  mem:
    secrets:
      - source: nowledge_license
        target: /etc/nowledge-mem/co.nowledge.mem.desktop/license.json
        mode: 0400

secrets:
  nowledge_license:
    file: ./secrets/license.json
```

The backend reads the same file; nothing else changes.

---

## What is **not** in this image

- The Tauri desktop GUI. Use the platform installer.
- Bundled OCR tooling for PDF/image ingestion. API-driven workflows are not
  affected; only drag-and-drop scanned-document ingest is.

---

## Troubleshooting

**`/health/details` returns `degraded` shortly after start.** Normal during the first
~60 s while Kuzu opens and the content store reconciles. The image's
`start_period` (90 s) accounts for this; `/livez` is green immediately. This is
distinct from `/health/details.embedding.degraded` (hash-fallback mode), which reflects
embedding configuration, not boot timing. See "Embedding status and search
quality" above.

**`nmem license activate` says "license file not found".** Make sure the
`./config` bind is mounted (`docker compose config` should list
`./config:/etc/nowledge-mem` under the `mem` service) and that the directory
exists. `./nmemctl up` creates it; if you wrote `compose.yaml` by hand, run
`mkdir -p ./config && docker run --rm -v "$PWD/config:/dst" busybox:stable chown -R 10001:10001 /dst`.

**Web UI loads but says "Web Client Not Available".** The image was built
without the SPA. This should not happen with the official image; please file a
bug. If you're building locally, ensure `npm run build:web` produced
`nowledge-graph/dist-web/`.

**MCP plugins won't install.** Plugin install needs network and may shell out
to `npx`/`uvx`. The default image trusts outbound HTTPS but does not include
those CLIs. For now, install plugins on the desktop app and copy
`./config/co.nowledge.mem.desktop/plugins.json` onto the server's `./config`
directory; first-class headless plugin install is on the roadmap.

**A file upload returned 500 and now every page in the UI fails.** The Kuzu
buffer pool exhausted. `docker compose restart mem` recovers; if it keeps
recurring, bump `mem_limit` per the table above or pin
`NOWLEDGE_KUZU_BUFFER_POOL_SIZE` explicitly. See "Memory and recovery"
above.

**Feed agent / knowledge agent hangs the container, /livez goes
"unhealthy".** Different cause from the buffer-pool wedge above: those
agents do many synchronous BGE-m3 ONNX embedding passes during context
gathering. Sync inference on CPU starves the asyncio event loop;
in-flight `httpx` LLM responses can't be serviced and report
`ReadTimeout` **even though the network and the LLM provider are
fine**. The agent retries, doing more inference, and memory climbs
toward `mem_limit`. Eventually Docker OOM-kills.

Confirm:

```bash
docker stats --no-stream nowledge-mem
# CPU near 200 %, memory near mem_limit → it's this failure mode.
docker logs nowledge-mem | grep -E "httpx.*Timeout|ReadTimeout" | tail -3
# Many of these → confirms the event-loop starvation pattern.
```

Recover and avoid recurrence:

```bash
docker compose restart mem        # kills the wedged agent loop
# Then BEFORE re-triggering feed/knowledge:
#   - Bump mem_limit to 8g per the table above. The default 4g is
#     sized for passive (graph + web UI + idle embedding); agent
#     flows need headroom for retries + the resident embedding model.
#   - AI Now is lighter and works inside 4g; feed/knowledge are the
#     heavyweights right now.
```

This is **not** a misconfigured LLM provider — verified by inspecting
on-disk state, all three agents (AI Now, feed, knowledge) read the
same `remote_llm.json`. The structural fix lives in the agent layer
(off-event-loop ONNX inference, batched embedding calls, bounded
retries) and is tracked upstream; for now, sizing the container
generously per the table above is the working mitigation.
