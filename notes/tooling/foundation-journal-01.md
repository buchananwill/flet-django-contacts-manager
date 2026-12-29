---
title: "Foundation: Session 1 Journal"
type: workflow
area: tooling
status: active
date: 2026-12-26
record_of: [../contacts/contacts-tracer-bullet-decisions.md]
---

# Foundation: Session 1 Journal

**Superseded as head by [session 2](foundation-journal-02.md),** closed at the close of session 1 on 2026-12-29 with
decision 28 and finding F10. This was the arc's first session. Decisions start at 1 and findings at F1, cited
project-wide as FND.D1 and FND.F1.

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
- After changing `notes.areas` in `.claude/sporran.json`, run `sporran.py sync .`, because `notes/_schema.md` lists the
  areas.
- **At the close of session 1, on 2026-12-26:** the plain page is on `feature/repo-foundation`, and its last code
  commit, f6aa395, passed 53 backend and 117 frontend tests. The restyled page is on `feature/contacts-styling` at
  6ab7fcf, where the frontend's 151 tests passed by its author's account only. Nothing is pushed, because there is no
  remote, and `main` holds only the harness.
- To run the restyled page, check out `feature/contacts-styling` and follow README.md. That branch is held by a worktree
  in session 1's temporary folder, so first stop the preview servers on ports 8002 and 8552, then run
  `git worktree list` and `git worktree remove <path>`. If the folder has already gone, run `git worktree prune`.
- The container holds three databases: `contacts` for the app, `contacts_design` with about 38 fictional contacts for
  demonstrations, and `contacts_fixes`, which is empty. `DATABASE_NAME` chooses between them.
- `Saved/` is git-ignored and exists only on this machine. It holds the review reports, the verification logs, and the
  restyled page's screenshots in `Saved/Design/`.
- A Flet page is drawn on a canvas. Judge it from screenshots, open a new tab to see new code, and expect the
  accessibility tree to lag the screen.

## 4. Next work

1. Harden the restyled page on `feature/contacts-styling`. The attempt in session 1 was stopped before it changed a
   file, so this starts from 6ab7fcf. Answer the two reports in `Saved/Reviews/feature-contacts-styling/`, under the
   rulings FND.D26, FND.D27 and FND.D28, and deliver FND.D22, FND.D24 and FND.D25. In the correctness report, F5, F9 and
   F18 are upheld, F2, F3 and F19 are upheld if they reproduce in the browser, and F20 is declined. In the shape report,
   F9 is upheld.
2. Verify the result, audit f6aa395 to its head, check it in Chrome, and merge it into `feature/repo-foundation`.
3. Ask the user before merging into `main`, and set the tracer bullet spec to `completed` with its `verified_by` in that
   merge.
4. Draft the first Python, Django and Flet rules from the reviewed code.
5. Specify login, which must exist before anyone off this machine can use the app.

## 5. Open items

1. **The user's verdict on the restyled page** is still to come. They have been shown it, and it follows the direction
   in FND.D23.
2. **An A to Z strip in the page's colours that jumps to a letter,** proposed by the styling delegate, is with the user.
3. **Whether a delete is refused when the contact has changed since it was shown** is with the user.
4. **The client's name, brand and trade, and when and on what screen the user presents,** are not known.
5. **Four helper servers of the styling delegate were left running,** on ports 8012, 8013 and 8553 to 8555. A permission
   check refused to stop them, and the user has not yet said whether to.
6. **Login must close the cross-site write gap** (FND.D12).
7. **The deployment spec must give the application its own least-privilege database role** (FND.D16).

## Decisions

- **1. The user, 2026-12-26: The suggested stack is Flet, Django and Postgres.** Postgres follows the user's existing
  SOP; the house styles for Flet and Django are established as the work goes.
- **2. This repository wears sporran's `core` and `postgres` packs only.** `typescript` and `web` cover languages the
  stack does not use. The `postgres` pack is taken to be the SOP FND.D1 refers to; the user has not confirmed that.
  - **AMENDED by the user, 2026-12-26:** The user confirmed that the postgres pack is the SOP.
- **3. Scripts live in `.claude/scripts` and notes in `notes`,** matching sporran's own layout and leaving the
  repository root free for the application.
- **4. The user, 2026-12-26: Flet serves a web frontend that reaches the data only through a Django HTTP API.** It must
  serve several users, across desktop and phone browsers.
- **5. The user, 2026-12-26: The product is a proof of concept to show a client, over the web.**
- **6. The user, 2026-12-26: The Python, Django and Flet rules are drafted in this repository first,** then offered to
  sporran for adoption once established.
- **7. The user, 2026-12-26: There is no GitHub remote for now.**
- **8. The user, 2026-12-26: This session aims to boot a skeleton:** a database schema, a Django backend and a dev
  server open in Chrome with minimal but correct CRUD. This widens the charter's first expectation of set-up only.
- **9. The user, 2026-12-26: The contacts tracer bullet spec is approved,** with one shared contact list and Postgres 16
  in Docker on port 5433. The user started Docker Desktop and permits its use.
- **10. The environment variables are fixed before the work is split:** `DATABASE_HOST`, `DATABASE_PORT`,
  `DATABASE_NAME`, `DATABASE_USER`, `DATABASE_PASSWORD`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` and `API_BASE_URL`. Each
  process loads a root `.env` with python-dotenv at its entry point, and a variable already set wins. The backend and
  frontend both rely on these names.
- **11. Two Sonnet implementers build the tracer bullet in parallel, one for the backend and one for the frontend.** The
  spec's HTTP contract is the seam between them. The backend implementer owns the shared root files, and the lead
  commits, so neither touches the other's files or the git index. No Python team is defined (FND.F1), so the arc-lead
  model defaults apply.
- **12. A cross-site page's ability to post to the local API is accepted until login exists.** The API has no
  authentication, so a page open in the same browser could create a contact on `127.0.0.1:8000`. The login spec must
  settle it.
- **13. The whole test suite needs a root `.env`,** the frontend tests included, because the Django settings have no
  fallbacks. One set-up step is cheaper than defaults that could hide a missing credential.
- **14. The result of an action is visible from where the user took it.** A delete's outcome shows on screen however far
  the list is scrolled, and starting an edit brings the form into view. At 390 px both would otherwise happen off
  screen, and the user would see nothing.
- **15. The page says a write was not made only when it knows that.** A known refusal (404, 409 or 422) and a request
  that was never sent are the only such cases. A 5xx, an unreadable success body or a lost connection after sending is
  reported as unknown, and the list reloads.
- **16. The development database uses its container's superuser; a least-privilege login role belongs to the deployment
  spec.** The database listens only on 127.0.0.1 and holds no real data, and the test run needs the right to create a
  database. This upholds the backend implementer's objection to a review finding.
- **17. The page says that a contact has changed or been deleted since it was opened, never by whom.** Naming someone
  else is wrong when the change was the user's own unanswered request, and the code that guessed at this was wrong in
  three further ways. The guess is removed, and with it the page's memory of an unanswered update. This amends decision
  18 of the tracer bullet spec, which the user approved with the words "someone else".
- **18. The list is brought up to date after a conflict and whenever the browser reconnects, and a reload keeps the
  user's place.** The rows stay on screen while new ones load, so the page does not jump to the top.
- **19. The user, 2026-12-26: The page is restyled by a UI/UX design specialist, to impress the client visually when the
  user presents it.** The work runs beside the reviews and hardening. The functions stay a proof of concept.
- **20. The styling is designed and built by one Opus design delegate on `feature/contacts-styling`, in its own worktree
  with its own database,** and merges back into the arc's branch after review. It is design work with no spec, so it is
  Opus's. The delegate may run the app and look at it, because a visual design cannot be judged unseen. What the page
  does (decisions 14 to 20 of the tracer bullet spec, FND.D14, FND.D15, FND.D17 and FND.D18) does not change; how it
  looks and where its parts sit may.
- **21. Every colour, font, radius, spacing and motion value lives in one theme module.** The client's brand is not
  known yet, and applying it should then change one file.
  - **AMENDED by decision FND.D25:** A rebrand changes the theme module and the files in the assets folder: fonts,
    loading image and tab icon.
- **22. The audit of 84b0159..f6aa395 found no way to lose data, and its fixes go on top of the new styling.** The
  styling rewrites the same page and tests, so fixing them twice would only make conflicts. Outstanding from it:
  - A request that fails unexpectedly after a reconnect must still serve the reload that the reconnect asked for.
  - The tests must cover a retry after a listed page fails, each row's email and phone line, and prompts and messages as
    the browser holds them. The simulated browser must reject a patch to a path it was never sent.
  - The API's 409 text must follow FND.D17 and stop saying that someone else made the change.
  - The styling delegate has the remaining one: a dialog must be locked while a request runs.
  - **AMENDED:** Also outstanding: with the reconnect handler removed, test_rows_stay_on_screen_while_new_ones_load
    waits for ever instead of failing, so every wait in the page tests needs a time limit.
- **23. The user, 2026-12-26: The styling evokes a traditional, perhaps nostalgic, palette: modern ease and robustness
  with a classic aesthetic.** This is what the user expects the client to appreciate, and it was relayed to the styling
  delegate while the design was in progress.
- **24. The frontend holds one HTTP client for the life of the server process,** opened and closed with it, and shared
  by every session because it carries no session state. It goes in with the fixes in FND.D22.
- **25. The page shows its own loading image and tab icon, never Flet's.** Flet's logo filled the screen while the page
  loaded in the lead's first Chrome check. Both are drawn from the page's own design and claim no brand, and they sit in
  the assets folder beside the fonts.
- **26. Each letter heads one group in the list.** The page files a name as the database sorts it (FND.F10): by its
  first letter or digit, with accents and stroked or joined Latin letters filed under their base letter. The page never
  reorders what the API returns.
- **27. With the form open, the keyboard moves through the whole form before it reaches the contacts, and still reaches
  them.** The page heading and `New contact` come before the contacts in reading order. When the form closes, focus goes
  to a control that is still usable.
- **28. The restyle's short success messages and its capitalising of words on a phone keyboard are kept.** The form now
  closes on a save, so without a message the user would not see that it worked. This allows two small additions beyond
  FND.D20.

## Findings

- **F1. Sporran has no Python, Django or Flet pack.** (reading the packs at cdeaaad, 2026-12-26) Its reviewers cover
  Postgres, TypeScript and React, so Python work has no style rules, reviewer or standing team yet; the arc-lead skill's
  delegate model defaults apply until it does.
- **F2. Flet 1.2.0 serves a web page on Python 3.14.3,** (a scratch install and browser render, 2026-12-26) although its
  package does not declare 3.14. A page rendered at 390 px wide from `ft.run(main, export_asgi_app=True)` under uvicorn.
  `ft.run` with `view=None` starts the desktop socket protocol instead, which never answers HTTP.
- **F3. Django Ninja 1.8.0 works on Django 6.1.4,** (a scratch request test, 2026-12-26) returning 201, 422 and its
  OpenAPI document. Returning a `(status, body)` tuple is deprecated in favour of `Status(status, body)`.
- **F4. Postgres 16 runs as a Windows service on port 5432 and accepts connections.** (local service and port checks,
  2026-12-26) Docker Desktop is installed but was not running. Chrome is installed.
- **F5. The `postgres:16` container sorts text by `en_US.utf8`, which already orders most names regardless of case.** (a
  query against the development container, 2026-12-26) A test of case-insensitive ordering proves nothing unless it uses
  names that differ only in case, such as `Bob` created before `bob`: `lower(name), id` keeps creation order, and plain
  `name` puts `bob` first.
- **F6. Refreshing the browser reattaches it to its existing Flet session, so the page shows its old state.** (the
  lead's Chrome check of 84b0159, 2026-12-26) The session's start function does not run again. `page.on_connect` fires
  on a reconnect.
- **F7. Icon buttons inside a Flet `ListTile` reach the browser's accessibility tree without names.** (the lead's Chrome
  check of 84b0159, 2026-12-26) The tile merges its text and one tooltip into a single group label, so a screen reader
  announces two unnamed buttons.
- **F8. The tracer bullet works in Chrome at 390 px and 1280 px.** (the lead's Chrome check of f6aa395, 2026-12-26)
  Create, edit, delete, refused input, a stale edit, a contact already deleted, a refresh with half-typed text, a server
  that is down, and a failed load followed by Retry were each performed, and the rows were checked through the API or in
  Postgres. The edits, the refused input and the stopped server were last performed on 84b0159; the refresh, delete,
  conflict and Retry on f6aa395.
- **F9. Building an `httpx.AsyncClient` takes about 500 ms here, and the page builds one for every request.** (the
  lead's timing of 8 calls of each kind on this machine, 2026-12-26) A list request took a median of 577 ms with a new
  client, 38 ms with a new client and no TLS set-up, and 34 ms on a shared client. The building is synchronous, so it
  stops every session on the server, against decision 20 of the tracer bullet spec.
- **F10. The database sorts names by their first letter or digit, looking past punctuation, and sorts `Ø`, `Æ` and `Ł`
  among O, A and L.** (queries against the development container, 2026-12-26) `(Amy)` falls between `Adams` and `Avery`,
  `@home` between `Hill` and `Hyde`, and `Ørsted` between `Oates` and `Ozu`. `Þór`, Cyrillic and Chinese names fall
  after Z.
