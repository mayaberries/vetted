# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

pets-appts (GitHub: `mayaberries/vetted`) is a FastAPI backend, an Astro admin
dashboard and per-clinic static sites for veterinary clinics, with a public,
key-authenticated booking widget. Scheduling comes from `../kalens` by git tag;
authentication is being extracted into `../xolo`, which reads this repo as its
source (story `XOLO-9` ends with this app running on a xolo tag).

Full documentation lives in **[`docs/`](docs/README.md)** — start at its index
and follow the table. Don't re-derive things it already answers. Docs follow the
workspace's `../docs/STYLE.md`.

Tasks live on the `VETTED` board in `../board` (cards, and notes in
`TICKETS/VETTED/`), never in this repo or in GitHub issues (turned off). How
tickets and test IDs work is the workspace's `../docs/WORKFLOW.md`.
`./verify.sh [TEST-ID …]` is the definition of done.

## Where to look first

|Working on|Read|
|---|---|
|`backend/` layering, permissions, conventions|[docs/architecture.md](docs/architecture.md)|
|What an entity means or why a field exists|[docs/domain.md](docs/domain.md)|
|`frontend/admin/`|[docs/admin-dashboard.md](docs/admin-dashboard.md)|
|`frontend/template/`, `frontend/sites/`|[docs/static-sites.md](docs/static-sites.md)|
|`backend/cli/`|[docs/admin-cli.md](docs/admin-cli.md)|
|Running or writing tests|[docs/testing.md](docs/testing.md)|
|"Is this a bug or a known gap?"|`../board/PROJECTS/VETTED/ROADMAP.md` and the `VETTED` tickets — **check before fixing**|
|Endpoint shapes|`docs/openapi.json`|

## Generate, don't hand-write

Migrations, `docs/openapi.json`, and lockfiles are **tool output**. Run
`alembic revision -m "..."`, `make openapi`, `make update-deps`, `npm install` —
then edit the result. Writing one by hand skips the bookkeeping (revision
chaining, schema derivation, version resolution) that's the whole point of the
tool. → [the full table](docs/development.md#-generate-dont-hand-write)

## Traps that cost real time

**Never `.set()` a nanostore from server code.** Astro runs `output: "server"`;
module state is shared by every concurrent request, so writing auth state at SSR
leaks one visitor's session into another's page. Writes belong in `onMounted`
only. → [details](docs/admin-dashboard.md#-nanostores-never-set-from-server-code)

**Astro Actions can't be driven with curl.** The CSRF origin check 403s, and
faking the header still won't yield a session cookie. Use Playwright to exercise
any flow that logs in.

**`astro dev` self-daemonizes.** It forks and the launching command exits, so it
won't block and a second call just says "already running". Use
`astro dev --background` / `status` / `logs` / `stop`.

**Permission rules live in two layers on purpose** — `app/api/dependencies/` and
`app/db/repositories/`. Grep both when changing one; they have drifted before.

**The backend login endpoint takes `username`, not `email`,** in its OAuth2 form —
the admin app posts the email address under the `username` key on purpose.

## House style

- Match the surrounding code's comment density and idiom. This codebase comments
  the *why* — non-obvious constraints, deliberate trade-offs — not the *what*.
- Not every layer is equally polished. An inconsistency is more likely an
  untouched corner than a decision; check the roadmap and the `VETTED` tickets on the board before "fixing" it.
- When you learn something non-obvious that isn't written down, add it to
  `docs/` rather than leaving it in a commit message.
