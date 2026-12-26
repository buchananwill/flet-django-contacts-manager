# Contacts Manager

A contacts manager: a Flet web page over a Django HTTP API, with the data in Postgres.

## Setup

Needs Python 3.14 and Docker. From the repository root, in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --group dev
Copy-Item .env.example .env
docker compose up -d --wait
python backend/manage.py migrate
```

## Run

Each server takes its own terminal, with the virtual environment active.

```powershell
python backend/manage.py runserver 127.0.0.1:8000   # API
python -m frontend.main                             # web page, http://127.0.0.1:8550
```

## Test

The database container must be running; the backend tests create their own database in it.

```powershell
python -m pytest
ruff check .
```

## Agent harness

The skills, agents, hooks and scripts under `.claude/`, and `notes/_schema.md`, are vendored from
[agentic-sporran](https://github.com/buchananwill/agentic-sporran) as ordinary committed files, so a clone works without
that repository. The notes tooling needs Python 3.12 or later and PyYAML.

With agentic-sporran checked out as a sibling directory:

- `python ../agentic-sporran/sporran.py check .` reports problems with the vendored files.
- `python ../agentic-sporran/sporran.py sync .` updates them.
