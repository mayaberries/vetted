#!/usr/bin/env bash
# verify.sh [TEST-ID ...]: pets-appts' definition of done (the workspace's docs/WORKFLOW.md).
#   With test IDs: the backend syntax check, then only the suites whose tests carry
#   those IDs (backend pytest, admin Vitest, admin Playwright), running only those
#   tests. Fails, before running anything, if no test carries an ID.
#   Without: the syntax check and every suite (backend, admin unit and e2e).
# Starts the database container if it's stopped, so Docker must be running.
set -euo pipefail
cd "$(dirname "$0")"

for id in "$@"; do
  [[ "$id" =~ ^[A-Z]{3}-[0-9]{3}$ ]] || { echo "verify.sh: \"$id\" isn't a test ID (XXX-NNN)" >&2; exit 2; }
done
all=$([ $# -eq 0 ] && echo 1 || echo 0)

# .venv stores absolute paths: a moved checkout leaves it broken, so rebuild it.
if ! .venv/bin/python -m pytest --version >/dev/null 2>&1; then
  rm -rf .venv && python3 -m venv .venv && .venv/bin/pip install -q -r backend/requirements.txt
fi
[ -f docker-compose.yml ] || make prepare-env
[ -d frontend/admin/node_modules ] || (cd frontend/admin && npm ci)

# Which suite carries each ID, asked of the test runners themselves: a grep
# also matches comments, strings and build output (__pycache__, dist/).
# Backend IDs come from the test_id marker, admin ones from test titles
# ("PLT-006: …"), hence the trailing colon in the patterns.
backend=() unit=() e2e=()
if [ $# -gt 0 ]; then
  titles=$(printf '%s:\n' "$@" | paste -sd'|' -)
  carried=$(cd backend && ../.venv/bin/python -m pytest --collect-only -q --list-test-ids 2>&1) \
    || { echo "$carried" >&2; echo "verify.sh: the backend suite doesn't collect" >&2; exit 1; }
  listed_unit=$(cd frontend/admin && npx vitest list -t "$titles" 2>&1) \
    || { echo "$listed_unit" >&2; echo "verify.sh: the admin unit suite doesn't collect" >&2; exit 1; }
  # Playwright exits 1 when the pattern matches nothing.
  listed_e2e=$(cd frontend/admin && npx playwright test --list --grep "$titles" 2>&1) || true
  for id in "$@"; do
    found=0
    if grep -qx "test-id: $id" <<<"$carried"; then backend+=("$id"); found=1; fi
    if grep -qE "(^| > )$id: " <<<"$listed_unit"; then unit+=("$id"); found=1; fi
    if grep -qE " › $id: " <<<"$listed_e2e"; then e2e+=("$id"); found=1; fi
    [ $found -eq 1 ] || { echo "verify.sh: no test carries $id" >&2; exit 1; }
  done
fi

.venv/bin/python -m compileall -q backend/app backend/cli backend/tests && echo "syntax ok"

if [ $all -eq 1 ] || [ ${#backend[@]} -gt 0 ]; then
  docker compose up -d db
  until docker compose exec -T db pg_isready -U postgres >/dev/null 2>&1; do sleep 1; done
  args=()
  for id in "${backend[@]+"${backend[@]}"}"; do args+=(--test-id "$id"); done
  (cd backend && ../.venv/bin/python -m pytest -v "${args[@]+"${args[@]}"}")
fi

if [ $all -eq 1 ]; then
  (cd frontend/admin && npm test)
  exit
fi
if [ ${#unit[@]} -gt 0 ]; then
  (cd frontend/admin && npx vitest run -t "$(printf '%s:\n' "${unit[@]}" | paste -sd'|' -)")
fi
if [ ${#e2e[@]} -gt 0 ]; then
  (cd frontend/admin && npx playwright test --grep "$(printf '%s:\n' "${e2e[@]}" | paste -sd'|' -)")
fi
