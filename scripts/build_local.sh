#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

UPSTREAM_REPO="${UPSTREAM_REPO:-Keeperorowner/NagramXF}"
UPSTREAM_WORKFLOW="${UPSTREAM_WORKFLOW:-canary.yml}"
UPSTREAM_BRANCH="${UPSTREAM_BRANCH:-canary}"
APP_NAME="${APP_NAME:-Telegram}"
PACKAGE_ID="${PACKAGE_ID:-fork.vaas1k.nagramx}"
APKTOOL_FRAMEWORK_DIR="$ROOT_DIR/.cache/apktool-framework"
KEYSTORE_PATH="${KEYSTORE_PATH:-$ROOT_DIR/.keystore/release.keystore}"
KEYSTORE_PASSWORD_FILE="${KEYSTORE_PASSWORD_FILE:-$ROOT_DIR/.keystore/password.txt}"
KEYSTORE_ALIAS="${KEYSTORE_ALIAS:-release}"
SIGNER_VER="1.3.0"
SIGNER_JAR="$ROOT_DIR/.cache/uber-apk-signer-${SIGNER_VER}.jar"

usage() {
  cat <<'EOF'
Usage:
  scripts/build_local.sh --canary [run_id]
  scripts/build_local.sh <apk_or_dir>
EOF
}

[ $# -ge 1 ] || { usage; exit 1; }

for cmd in apktool java python3; do
  command -v "$cmd" >/dev/null || { echo "Missing required command: $cmd" >&2; exit 1; }
done

if [ -z "${KEYSTORE_PASSWORD:-}" ]; then
  [ -f "$KEYSTORE_PASSWORD_FILE" ] || {
    echo "Missing keystore password file: $KEYSTORE_PASSWORD_FILE (or set KEYSTORE_PASSWORD)" >&2
    exit 1
  }
  KEYSTORE_PASSWORD="$(<"$KEYSTORE_PASSWORD_FILE")"
fi
[ -f "$KEYSTORE_PATH" ] || { echo "Missing keystore: $KEYSTORE_PATH" >&2; exit 1; }

if [ ! -f "$SIGNER_JAR" ]; then
  mkdir -p "$ROOT_DIR/.cache"
  echo "Downloading uber-apk-signer ${SIGNER_VER}..."
  curl -fSL -o "$SIGNER_JAR" \
    "https://github.com/patrickfav/uber-apk-signer/releases/download/v${SIGNER_VER}/uber-apk-signer-${SIGNER_VER}.jar"
fi

declare -a APKS=()
if [ "$1" = "--canary" ]; then
  command -v gh >/dev/null || { echo "Missing required command: gh" >&2; exit 1; }
  RUN_ID="${2:-}"
  if [ -z "$RUN_ID" ]; then
    CANDIDATES=$(gh run list --repo "$UPSTREAM_REPO" \
      --workflow "$UPSTREAM_WORKFLOW" --branch "$UPSTREAM_BRANCH" \
      --status success --limit 20 --json databaseId --jq '.[].databaseId')
    for id in $CANDIDATES; do
      if gh api "repos/$UPSTREAM_REPO/actions/runs/$id/artifacts" \
           --jq '.artifacts[] | select(.expired==false) | .id' | grep -q .; then
        RUN_ID="$id"
        break
      fi
    done
  fi
  [ -n "$RUN_ID" ] || { echo "No successful $UPSTREAM_WORKFLOW run with live artifacts." >&2; exit 1; }

  echo "Downloading canary artifacts from $UPSTREAM_REPO run $RUN_ID..."
  rm -rf "$ROOT_DIR/upstream"
  gh run download "$RUN_ID" --repo "$UPSTREAM_REPO" --dir "$ROOT_DIR/upstream"
  while IFS= read -r -d '' apk; do
    APKS+=("$apk")
  done < <(find "$ROOT_DIR/upstream" -name '*.apk' -print0 | sort -z)
elif [ -d "$1" ]; then
  while IFS= read -r -d '' apk; do
    APKS+=("$apk")
  done < <(find "$1" -name '*.apk' -print0 | sort -z)
elif [ -f "$1" ]; then
  APKS+=("$1")
else
  echo "Path not found: $1" >&2
  exit 1
fi

[ ${#APKS[@]} -gt 0 ] || { echo "No APK files found to process." >&2; exit 1; }

WORK_TMP="$(mktemp -d "$ROOT_DIR/.build_tmp.XXXXXX")"
cleanup() { rm -rf "$WORK_TMP"; }
trap cleanup EXIT

if [ -f "$ROOT_DIR/.keystore/telegram_api.env" ] && { [ -z "${TELEGRAM_APP_ID:-}" ] || [ -z "${TELEGRAM_APP_HASH:-}" ]; }; then
  while IFS='=' read -r k v; do
    case "$k" in
      TELEGRAM_APP_ID) : "${TELEGRAM_APP_ID:=$v}" ;;
      TELEGRAM_APP_HASH) : "${TELEGRAM_APP_HASH:=$v}" ;;
    esac
  done < "$ROOT_DIR/.keystore/telegram_api.env"
fi
GOOGLE_SERVICES_JSON="${GOOGLE_SERVICES_JSON:-$ROOT_DIR/.keystore/google-services.json}"

mkdir -p "$WORK_TMP/out" "$ROOT_DIR/dist" "$APKTOOL_FRAMEWORK_DIR"
patch_args=()
if [ -n "$PACKAGE_ID" ]; then
  patch_args+=(--package-id "$PACKAGE_ID")
fi
cred_args=()
if [ -n "${TELEGRAM_APP_ID:-}" ] && [ -n "${TELEGRAM_APP_HASH:-}" ]; then
  cred_args+=(--app-id "$TELEGRAM_APP_ID" --app-hash "$TELEGRAM_APP_HASH")
fi
if [ -f "$GOOGLE_SERVICES_JSON" ]; then
  cred_args+=(--google-services "$GOOGLE_SERVICES_JSON")
fi

for apk in "${APKS[@]}"; do
  base="$(basename "$apk")"
  stem="$(sed -E 's/\(([^)]*)\)/-\1/g' <<<"${base%.apk}")"
  work_dir="$WORK_TMP/work"
  orig_dir="$WORK_TMP/work-orig"
  rm -rf "$work_dir" "$orig_dir"

  echo "Processing: $base"
  _JAVA_OPTIONS="-Xmx4g" apktool d -p "$APKTOOL_FRAMEWORK_DIR" "$apk" -o "$work_dir" -f
  cp -R "$work_dir" "$orig_dir"
  python3 "$ROOT_DIR/scripts/patch_apk.py" "$work_dir" "$APP_NAME" "${patch_args[@]}"
  diff -ru "$orig_dir" "$work_dir" > "$ROOT_DIR/dist/${stem}-stealth.diff" || true
  if [ ${#cred_args[@]} -gt 0 ]; then
    python3 "$ROOT_DIR/scripts/patch_apk.py" "$work_dir" "$APP_NAME" --credentials-only "${cred_args[@]}"
  fi
  _JAVA_OPTIONS="-Xmx4g" apktool b -p "$APKTOOL_FRAMEWORK_DIR" "$work_dir" -o "$WORK_TMP/out/${stem}-stealth.apk"
  rm -rf "$work_dir" "$orig_dir"
done

echo "Signing APKs..."
java -jar "$SIGNER_JAR" \
  --apks "$WORK_TMP/out" \
  --ks "$KEYSTORE_PATH" \
  --ksAlias "$KEYSTORE_ALIAS" \
  --ksPass "$KEYSTORE_PASSWORD" \
  --ksKeyPass "$KEYSTORE_PASSWORD" \
  --overwrite

echo "Verifying signatures..."
java -jar "$SIGNER_JAR" --onlyVerify --apks "$WORK_TMP/out"

mv -f "$WORK_TMP/out/"*.apk "$ROOT_DIR/dist/"
echo "Done. Output in $ROOT_DIR/dist/:"
ls -lh "$ROOT_DIR/dist/"*.apk "$ROOT_DIR/dist/"*.diff
