#!/usr/bin/env bash
#
# Runs every test.
#
#   tools/run-tests.sh
#
# The browser tests need Playwright, which is not part of this repo. Install it
# once, anywhere outside it (about 200 MB):
#
#   mkdir -p ~/.cache/glassblock-test && cd ~/.cache/glassblock-test
#   npm install playwright && npx playwright install chromium
#
# and name the folder:
#
#   PLAYWRIGHT_DIR=~/.cache/glassblock-test tools/run-tests.sh
#
# Without it they are skipped, and the last line says so.
set -euo pipefail

cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
fail=0
skipped=""

echo "==> converter and rule checker"
python3 tools/test-convert.py || fail=1

echo
echo "==> element hiding generators"
python3 tools/test-cosmetic.py || fail=1

echo
echo "==> the shipped rule files"
python3 tools/check-rules.py || fail=1

echo
echo "==> the extension in Chromium"
if [[ -n "${PLAYWRIGHT_DIR:-}" ]]; then
  node tools/test-browser.mjs || fail=1
else
  echo "  SKIP  PLAYWRIGHT_DIR is not set"
  skipped=" (browser tests skipped)"
fi

echo
if (( fail )); then
  echo "FAILED"
else
  echo "All good$skipped."
fi
exit $fail
