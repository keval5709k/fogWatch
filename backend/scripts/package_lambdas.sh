#!/usr/bin/env bash
set -euo pipefail

# Packages FogWatch AWS Lambda deployment ZIPs with `fogwatch/` at the archive root.
# No nested `backend/` wrapper directory is included.
# Local-only files (local_server.py, tests/, .venv/, __pycache__) are excluded.
# Note: AWS Lambda Python 3.12 runtime already provides boto3/botocore.
# Pass --with-deps to also vendor backend/requirements.txt into each ZIP.

WITH_DEPS=false
if [[ "${1:-}" == "--with-deps" ]]; then
  WITH_DEPS=true
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DIST_DIR="${BACKEND_DIR}/dist"
STAGE_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "${STAGE_DIR}"
}
trap cleanup EXIT

mkdir -p "${DIST_DIR}"
cp -R "${BACKEND_DIR}/fogwatch" "${STAGE_DIR}/fogwatch"
find "${STAGE_DIR}/fogwatch" -type d -name "__pycache__" -exec rm -rf {} +
find "${STAGE_DIR}/fogwatch" -type f -name "*.py[cod]" -delete

if [[ "${WITH_DEPS}" == "true" ]]; then
  pip3 install --target "${STAGE_DIR}" -r "${BACKEND_DIR}/requirements.txt" --upgrade
fi

rm -f "${DIST_DIR}/fogwatch-api.zip" "${DIST_DIR}/fogwatch-monitor.zip"

(
  cd "${STAGE_DIR}"
  zip -rq "${DIST_DIR}/fogwatch-api.zip" .
  zip -rq "${DIST_DIR}/fogwatch-monitor.zip" .
)

echo "Created:"
echo "  ${DIST_DIR}/fogwatch-api.zip (handler: fogwatch.api_handler.handler)"
echo "  ${DIST_DIR}/fogwatch-monitor.zip (handler: fogwatch.monitor_handler.handler)"
