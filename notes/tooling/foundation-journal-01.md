---
title: "Foundation: Session 1 Journal"
type: workflow
area: tooling
status: active
date: 2026-12-26
record_of: []
---

# Foundation: Session 1 Journal

**This is the head of the thread**, the arc's first session. Decisions start at 1 and findings at F1, cited project-wide
as FND.D1 and FND.F1.

## Reading order for a fresh context

1. §2, §4 and §5 below, then §3 for the operational manual.
2. Earlier decisions and findings only where this journal cites them, each with `journal.py show <id>`. **Do not read
   any journal end to end**, this one included.

## 1. The arc's charter

Set up the contacts-manager repository and its tooling: the vendored agent harness, then the development environment and
house styles for Python, Flet and Django. The user expects this first arc to go little further than repository and
tooling set-up.

## 2. State as at bootstrap

- Branch `feature/repo-foundation`, cut from `main` at 490982b; the FND claim was merged into both. There is no remote.
- Harness vendored from agentic-sporran cdeaaad: 24 files, `sporran.py check` reports 0 problems, `verify --rules`
  reports 0 failures.
- There is no application code and no test suite, so there is no test figure.
- This machine has Python 3.14.3, a psql 16.1 client and Docker 29.3.1. `uv` and `gh` were not on Git Bash's PATH.
  Whether a Postgres server runs here was not checked.

## 3. Operational manual

- **A user-level skill overrides the project skill of the same name.** Until the user-level copies are moved aside,
  `arc-lead`, `low-entropy-design`, `planning-session`, `review-format` and `spec-fidelity` load from the user's own
  folder, and the `arc-lead` there names `Scripts/review.py`. The path here is `.claude/scripts/review.py`.
- Run `sporran.py` from the sibling checkout, `../agentic-sporran`. It syncs only from a clean commit.

## 4. Next work

1. Settle the open items with the user.
2. Write the decision spec for the development environment: the Python version, the dependency manager, lint, types,
   tests and the local Postgres.
3. Draft the first Python house-style rules with it.

## 5. Open items

1. **How Flet reaches the data.** Flet as a client of a Django HTTP API, or Flet in the same Python process using the
   Django ORM directly.
2. **Where the app runs,** and whether it has one user or several.
3. **Where the Python, Django and Flet rules are written:** as new sporran packs, or in this repository first.
4. **Whether the `postgres` pack is the whole of the Postgres SOP** (FND.D2).
5. **Whether to create a GitHub remote.**

## Decisions

- **1. The user, 2026-12-26: The suggested stack is Flet, Django and Postgres.** Postgres follows the user's existing
  SOP; the house styles for Flet and Django are established as the work goes.
- **2. This repository wears sporran's `core` and `postgres` packs only.** `typescript` and `web` cover languages the
  stack does not use. The `postgres` pack is taken to be the SOP FND.D1 refers to; the user has not confirmed that.
- **3. Scripts live in `.claude/scripts` and notes in `notes`,** matching sporran's own layout and leaving the
  repository root free for the application.

## Findings

- **F1. Sporran has no Python, Django or Flet pack.** (reading the packs at cdeaaad, 2026-12-26) Its reviewers cover
  Postgres, TypeScript and React, so Python work has no style rules, reviewer or standing team yet; the arc-lead skill's
  delegate model defaults apply until it does.
