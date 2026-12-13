#!/usr/bin/env bash
# Обновляет сервис app в compose-стеке, но только если образ подписан
# workflow ci-demo (cosign, keyless). Заменяет Watchtower.
set -euo pipefail

IMAGE=${IMAGE:-ghcr.io/k0t1k228/ci-demo}
TAG=${TAG:-latest}
STACK_DIR=${STACK_DIR:-$(cd "$(dirname "$0")/.." && pwd)}
ID_RE='^https://github\.com/k0t1K228/ci-demo/\.github/workflows/ci\.yml@refs/(heads/main|tags/v.+)$'
ISSUER=https://token.actions.githubusercontent.com

cd "$STACK_DIR"

if ! OUT=$(cosign verify "$IMAGE:$TAG" \
      --certificate-identity-regexp "$ID_RE" \
      --certificate-oidc-issuer "$ISSUER" 2>/dev/null); then
  echo "REFUSED: у $IMAGE:$TAG нет подписи workflow ci-demo, обновление пропущено" >&2
  exit 1
fi

DIGEST=$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["critical"]["image"]["docker-manifest-digest"])')
[[ $DIGEST =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "ERROR: неожиданный digest: $DIGEST" >&2; exit 1; }

NEW="$IMAGE@$DIGEST"
CUR=$(sed -n 's/^APP_IMAGE=//p' .env 2>/dev/null || true)
if [ "$CUR" = "$NEW" ]; then
  echo "up to date: $NEW"
  exit 0
fi

docker pull "$NEW"
TMP=$(mktemp .env.XXXXXX)
{ grep -v '^APP_IMAGE=' .env 2>/dev/null || true; echo "APP_IMAGE=$NEW"; } > "$TMP"
mv "$TMP" .env
docker compose up -d app
echo "UPDATED: $NEW"
