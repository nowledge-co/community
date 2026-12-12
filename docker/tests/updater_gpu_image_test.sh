#!/usr/bin/env bash
set -euo pipefail

docker_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
server="${1:-$docker_dir/updater/server.sh}"
scheduler="${2:-$docker_dir/updater/scheduler.sh}"
fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
mkdir -p "$fixture"/{bin,compose,snapshot/{cache,data,config},updater/cache}
sed "s|/opt/|$fixture/|g" "$server" > "$fixture/server.sh"
sed "s|/opt/|$fixture/|g" "$scheduler" > "$fixture/scheduler.sh"

REAL_DATE="$(command -v date)"
export REAL_DATE
export PATH="$fixture/bin:$PATH"
export NOWLEDGE_MEM_IMAGE=docker.io/nowledgelabs/mem
export NOWLEDGE_UPDATER_TOKEN=test-token
export NOWLEDGE_MEM_CONTAINER=mem-test NOWLEDGE_MEM_SERVICE=mem
export NOWLEDGE_COMPOSE_PROJECT_DIR=/srv/fixture
export NOWLEDGE_LIVEZ_TIMEOUT_SECONDS=1 NOWLEDGE_SNAPSHOT_RETAIN=3 NOWLEDGE_PULL_INTERVAL_SECONDS=3600
export DOCKER_LOG="$fixture/docker.log"
export RUNNING_IMAGE="$NOWLEDGE_MEM_IMAGE:0.10.130-vulkan"
export CONFIG_FILES=/srv/fixture/compose.yaml,/srv/fixture/compose.updater.yaml
export CACHED_TAGS="0.10.131 0.10.132-vulkan 0.10.133-cuda"
export OVERLAY_SUFFIX=""
# Manually installed stacks do not have an nmemctl state file.
touch "$fixture/compose/compose.yaml" "$fixture/compose/compose.updater.yaml"
printf 'NMEM_IMAGE_TAG=0.10.130-vulkan\n' > "$fixture/compose/.env"

cat > "$fixture/bin/docker" <<'FAKE'
#!/usr/bin/env bash
set -eu
printf '%s\n' "$*" >> "$DOCKER_LOG"
case "$1" in
  inspect)
    case "$*" in
      *"json .Id"*)
        jq -nc --arg image "$RUNNING_IMAGE" --arg files "$CONFIG_FILES" \
          '["fixture-container-id",$image,"gpu-fixture",$files,"mem"]'
        ;;
      *Config.Image*) printf '%s\n' "$RUNNING_IMAGE" ;;
      *project.config_files*) printf '%s\n' "$CONFIG_FILES" ;;
      *compose.project*) printf 'gpu-fixture\n' ;;
    esac
    ;;
  images)
    for tag in $CACHED_TAGS; do printf '%s:%s\n' "$NOWLEDGE_MEM_IMAGE" "$tag"; done
    ;;
  image)
    for tag in $CACHED_TAGS; do
      if [[ "$3" == "$NOWLEDGE_MEM_IMAGE:$tag" ]]; then exit 0; fi
    done
    exit 1
    ;;
  compose)
    case " $* " in
      *" config "*)
        printf '{"services":{"mem":{"image":"%s:%s%s"}}}\n' \
          "$NOWLEDGE_MEM_IMAGE" "$NMEM_IMAGE_TAG" "$OVERLAY_SUFFIX"
        ;;
      *" up "*)
        if [[ "$NMEM_IMAGE_TAG" == "${FAIL_RECREATE_TAG:-}" ]]; then exit 1; fi
        printf 'recreated %s%s\n' "$NMEM_IMAGE_TAG" "$OVERLAY_SUFFIX" >> "$DOCKER_LOG"
        ;;
      *) exit 1 ;;
    esac
    ;;
  pull|stop) ;;
  start) [[ "${FAIL_START:-0}" == 0 ]] ;;
  exec) printf '{"status":"healthy"}\n' ;;
  *) exit 1 ;;
esac
FAKE
printf '#!/bin/sh\nprintf "Avail\\n100000\\n"\n' > "$fixture/bin/df"
cat > "$fixture/bin/date" <<'FAKE'
#!/bin/sh
if [ "$*" = "-u +%Y%m%dT%H%M%SZ" ]; then
  printf '20261212T010000Z\n'
else
  exec "$REAL_DATE" "$@"
fi
FAKE
cat > "$fixture/bin/sleep" <<'FAKE'
#!/bin/sh
[ "$1" != 3600 ] || kill "$PPID"
FAKE
chmod +x "$fixture/bin/"*

fail() {
  printf '%s\n' "$1" >&2
  cat "$fixture/response" "$DOCKER_LOG" "$fixture/audit" >&2
  exit 1
}

request() {
  : > "$DOCKER_LOG"
  printf '%s HTTP/1.0\r\nAuthorization: Bearer test-token\r\n\r\n' "$1" |
    sh "$fixture/server.sh" > "$fixture/response" 2> "$fixture/audit"
  grep -q "^HTTP/1.0 $2 " "$fixture/response" || fail "expected HTTP $2 for $1"
}

request 'POST /pull?tag=0.10.132' 200
grep -Fxq "pull $NOWLEDGE_MEM_IMAGE:0.10.132-vulkan" "$DOCKER_LOG" || fail 'pull changed the GPU variant'

request 'GET /status' 200
tail -n 1 "$fixture/response" | jq -e '.cached_tags == ["0.10.132"]' >/dev/null ||
  fail 'CPU or CUDA image appeared ready for Vulkan'

request 'POST /apply?tag=0.10.131' 412
! grep -q '^stop ' "$DOCKER_LOG" || fail 'applied CPU-only cache to Vulkan'

request 'POST /apply?tag=0.10.132' 202
wait_for_apply() {
  for _ in {1..100}; do
    if [[ ! -d "$fixture/snapshot/cache/_upgrade.lock.d" ]]; then return; fi
    /bin/sleep .02
  done
  fail 'apply kept its lock'
}
wait_for_apply
grep -q ' up .*--pull never ' "$DOCKER_LOG" || fail 'apply can pull during recreation'
grep -Fxq 'recreated 0.10.132-vulkan' "$DOCKER_LOG" || fail 'did not recreate Vulkan'
grep -Fxq 'NMEM_IMAGE_TAG=0.10.132-vulkan' "$fixture/compose/.env" || fail 'GPU pin was not persisted'
grep -q 'APPLY done' "$fixture/audit" || fail 'apply did not finish'

export OVERLAY_SUFFIX=-vulkan
rm "$fixture/compose/.env"
export CONFIG_FILES="$fixture/compose/compose.yaml,$fixture/compose/compose.updater.yaml"
request 'POST /pull?tag=0.10.132' 200
grep -Fxq "pull $NOWLEDGE_MEM_IMAGE:0.10.132-vulkan" "$DOCKER_LOG" || fail 'did not respect mounted overlay'

# Force Compose to remove the old container and fail recreation. The
# original was launched with a shell override, so its .env points at CPU.
export OVERLAY_SUFFIX="" FAIL_RECREATE_TAG=0.10.132-vulkan FAIL_START=1
printf 'NMEM_IMAGE_TAG=0.10.130\n' > "$fixture/compose/.env"
request 'POST /apply?tag=0.10.132' 202
wait_for_apply
grep -Fxq 'recreated 0.10.130-vulkan' "$DOCKER_LOG" || fail 'rollback changed the GPU variant'
grep -Fxq 'NMEM_IMAGE_TAG=0.10.130' "$fixture/compose/.env" || fail 'rollback did not restore the old .env'
snapshot_count=$(find "$fixture/snapshot/cache" -name '_pre-upgrade-*.tar.gz' | wc -l)
[[ "$snapshot_count" -eq 2 ]] || fail 'two applies in one second overwrote a snapshot'
unset FAIL_RECREATE_TAG FAIL_START

export CONFIG_FILES="$CONFIG_FILES,$fixture/compose/unregistered.yaml"
request 'POST /apply?tag=0.10.132' 412
! grep -q '^stop ' "$DOCKER_LOG" || fail 'incomplete overlay stack stopped the app'

: > "$DOCKER_LOG"
{ sh "$fixture/scheduler.sh" >/dev/null 2>&1 || true; } 2>/dev/null
grep -Fxq "pull $RUNNING_IMAGE" "$DOCKER_LOG" || fail 'GPU scheduler stopped warming the pinned variant'
! grep -q '^pull .*:latest$' "$DOCKER_LOG" || fail 'GPU scheduler pulled the CPU image'

export RUNNING_IMAGE="$NOWLEDGE_MEM_IMAGE:0.10.130"
request 'POST /pull?tag=0.10.131' 200
grep -Fxq "pull $NOWLEDGE_MEM_IMAGE:0.10.131" "$DOCKER_LOG" || fail 'CPU pull changed behavior'
printf 'updater GPU image tests passed\n'
