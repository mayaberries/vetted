#!/usr/bin/env bash
# verify.sh [TEST-ID ...]: pets-appts' definition of done (the workspace's docs/WORKFLOW.md).
#   With test IDs: the backend syntax check, then only the suites whose tests carry
#   those IDs (backend pytest, admin Vitest, admin Playwright), running only those
#   tests. Fails if an ID is in no test.
#   Without: the syntax check and every suite (backend, admin unit and e2e).
# Starts the database container if it's stopped, so Docker must be running.
set -euo pipefail
cd "$(dirname "$0")"

backend=() unit=() e2e=()
for id in "$@"; do
  [[ "$id" =~ ^[A-Z]{3}-[0-9]{3}$ ]] || { echo "verify.sh: \"$id\" isn't a test ID (XXX-NNN)" >&2; exit 2; }
  found=0
  # _plugins/ only names IDs as examples; no test lives there.
  if grep -rqE --exclude-dir=_plugins "\b$id\b" backend/tests; then backend+=("$id"); found=1; fi
  if grep -rqE "\b$id\b" frontend/admin/tests/unit 2>/dev/null; then unit+=("$id"); found=1; fi
  if grep -rqE "\b$id\b" frontend/admin/tests --include='*.spec.ts' 2>/dev/null; then e2e+=("$id"); found=1; fi
  [ $found -eq 1 ] || { echo "verify.sh: no test carries $id" >&2; exit 1; }
done
all=$([ $# -eq 0 ] && echo 1 || echo 0)

# .venv stores absolute paths: a moved checkout leaves it broken, so rebuild it.
if ! .venv/bin/python -m pytest --version >/dev/null 2>&1; then
  rm -rf .venv && python3 -m venv .venv && .venv/bin/pip install -q -r backend/requirements.txt
fi
.venv/bin/python -m compileall -q backend/app backend/cli backend/tests && echo "syntax ok"

if [ $all -eq 1 ] || [ ${#backend[@]} -gt 0 ]; then
  [ -f docker-compose.yml ] || make prepare-env
  docker compose up -d db
  until docker compose exec -T db pg_isready -U postgres >/dev/null 2>&1; do sleep 1; done
  args=()
  for id in "${backend[@]+"${backend[@]}"}"; do args+=(--test-id "$id"); done
  (cd backend && ../.venv/bin/python -m pytest -v "${args[@]+"${args[@]}"}")
fi

join() { local IFS='|'; echo "$*"; }
if [ $all -eq 1 ] || [ ${#unit[@]} -gt 0 ] || [ ${#e2e[@]} -gt 0 ]; then
  [ -d frontend/admin/node_modules ] || (cd frontend/admin && npm ci)
fi
if [ $all -eq 1 ]; then
  (cd frontend/admin && npm test)
  exit
fi
if [ ${#unit[@]} -gt 0 ]; then
  (cd frontend/admin && npx vitest run -t "$(join "${unit[@]}")")
fi
if [ ${#e2e[@]} -gt 0 ]; then
  (cd frontend/admin && npx playwright test --grep "$(join "${e2e[@]}")")
fi
