# CLAUDE.md

What this project is, and how its harness is updated: [README.md](./README.md).

## Rules

- **Never edit a vendored file here.** [sporran.lock](./.claude/sporran.lock) lists them. Change the file in
  agentic-sporran, commit it there, then sync.
- **Work on a topic branch cut from `main`** (`feature/<slug>`, `fix/<slug>`, `docs/<slug>`), and merge it back with
  `--no-ff`.
- **Database work follows the `postgres-safety` skill.**
- **Flet and Django have no house style yet.** Do not treat a pattern in the code as a convention until a recorded
  decision makes it one.

## Commands

- `python .claude/scripts/notes_schema.py check` checks the notes.
- `python .claude/scripts/journal.py brief --arc <slug>` starts a session on an arc.
- `python -m pip install --group dev` installs every dependency; first-time setup is in [README.md](./README.md#setup).
- `docker compose up -d --wait` starts the database; `python backend/manage.py migrate` applies the schema.
- `python backend/manage.py runserver 127.0.0.1:8000` runs the API; `python -m frontend.main` runs the web page.
- `python -m pytest` runs both test suites against the running database; `ruff check .` lints.
