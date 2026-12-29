---
title: "Foundation: Session 2 Journal"
type: workflow
area: tooling
status: active
date: 2026-12-29
record_of: [../contacts/contacts-tracer-bullet-decisions.md]
---

# Foundation: Session 2 Journal

**This is the head of the thread**, continuing [session 1](foundation-journal-01.md). Decisions continue at 29 and
findings at F11, cited project-wide as FND.D29 and FND.F11.

## Reading order for a fresh context

1. §2, §4 and §5 below, then §3 for the operational manual.
2. Earlier decisions and findings only where this journal cites them, each with `journal.py show <id>`. **Do not read
   any journal end to end**, this one included.

## 1. The arc's charter

Set up the contacts-manager repository and its tooling: the vendored agent harness, then the development environment and
house styles for Python, Flet and Django. The user expects this first arc to go little further than repository and
tooling set-up.

## 2. State as at bootstrap

- Measured on 2026-12-29 at 8b26722, on `feature/repo-foundation`: 53 backend and 214 frontend tests pass, and
  `ruff check` and `ruff format --check` are clean.
- The branch holds the backend, the restyled page and every fix the session 1 reviews asked for. `main` holds only the
  harness. The remote is https://github.com/buchananwill/flet-django-contacts-manager, which is public, and it holds
  these two branches.
- Checked in Chromium at 1280, 844 and 390 px: create, edit, a stale edit, delete, the keyboard order with and without a
  notice, a message while the window narrows, a stopped server, Retry, and the empty page. Saved and created rows were
  read back through the API.
- Not checked: a real screen reader, a real phone, Firefox or Safari.

## 3. Operational manual

- **A user-level skill overrides the project skill of the same name.** Where such copies exist, `arc-lead`,
  `low-entropy-design`, `planning-session`, `review-format` and `spec-fidelity` load from the user's own folder, and the
  `arc-lead` there names `Scripts/review.py`. The path here is `.claude/scripts/review.py`.
- Run `sporran.py` from the sibling checkout, `../agentic-sporran`. It syncs only from a clean commit.
- After changing `notes.areas` in `.claude/sporran.json`, run `sporran.py sync .`, because `notes/_schema.md` lists the
  areas.
- To run the app, follow README.md. A new clone needs nothing else.
- On the machine of sessions 1 and 2 only, the container also holds `contacts_design`, with fictional contacts for
  demonstrations, and `contacts_fixes`, which is empty and for checks that change data. `DATABASE_NAME` chooses between
  them.
- `Saved/` is git-ignored and exists only on that machine. It holds the review reports, the verification logs, and the
  screenshots in `Saved/Design/` and `Saved/Verification/hardening/`. No open work depends on it.
- A Flet page is drawn on a canvas. Judge it from screenshots, open a new tab to see new code, and expect the
  accessibility tree to lag the screen. A change to the server's code needs a restart.
- To read the Tab order, turn on the accessibility tree by clicking `flt-semantics-placeholder`, press Tab, and read the
  label of the focused element.

## 4. Next work

1. Audit f6aa395 to the head of `feature/repo-foundation`. The restyle was reviewed at 6ab7fcf. The fixes since then
   split its page into new modules, and have not been reviewed.
2. Ask the user before merging into `main`, and set the tracer bullet spec to `completed` with its `verified_by` in that
   merge.
3. Draft the first Python, Django and Flet rules from the reviewed code.
4. Specify login, which must exist before anyone off this machine can use the app.

## 5. Open items

1. **The user's verdict on the restyled page** is still to come. It follows the direction in FND.D23. Save is now
   slightly inset on a wide window (FND.D31).
2. **An A to Z strip in the page's colours that jumps to a letter,** proposed by the styling delegate, is with the user.
3. **Whether a delete is refused when the contact has changed since it was shown** is with the user.
4. **The client's name, brand and trade, and when and on what screen the user presents,** are not known.
5. **Flet's name still shows for a moment while the page loads,** as the tab's title and in the installed app's
   manifest, followed by its own `Working...` ring. `ft.run` takes no name for them.
6. **Login must close the cross-site write gap** (FND.D12), and must not put a session's cookie or credential on the
   shared HTTP client (FND.D24).
7. **The deployment spec must give the application its own least-privilege database role** (FND.D16).

## Decisions

- **29. The user, 2026-12-29: The outstanding review findings are fixed with no further reviews, the spec is not set to
  completed, and everything not on `main` lives on one feature branch,** so that a colleague has one place to continue
  from. It merges into `main` only if every production gate is met, even for a prototype.
- **30. `feature/repo-foundation` is the one branch, and it is not merged into `main`.** The fixes to its restyled page
  are unreviewed, by the user's ruling in FND.D29, and the user's verdict on the look is still to come.
  `feature/contacts-styling` was merged into it and deleted.
- **31. On a wide window, a strip as tall as the window stands between the panel and the contacts, and the keyboard
  meets it between them.** It delivers FND.D27: Flet offers no control over the order of Tab (FND.F11), and the strip
  makes Flutter's own order right. It is unseen until focused, and pressing it scrolls to the first contact. The order
  also needs the form's buttons to start no further left than the text in its fields, which is why Save is inset.
- **32. Every finding upheld or left open in the two restyle reviews and the third audit is fixed, and F20 of the
  correctness report stays declined.** F2, F3 and F19 of the correctness report were reproduced in the browser first.
- **33. The user, 2026-12-29: Pressing a contact's email or phone number copies it to the clipboard.** The browser
  copies it during the press, because Safari allows it at no other time, and a message says what was copied.
  - Browsers offer the clipboard only over HTTPS or on the same machine, and the page cannot tell when a copy failed, so
    the deployment must use HTTPS.

## Findings

- **F11. Flutter's Tab order takes the topmost control, then the leftmost of all those level with it.** (reproduced in
  the browser and traced, 2026-12-29) A panel beside a list is therefore crossed back and forth. A text field counts
  from the left of its text, not of its box.
- **F12. Retry after a listed page failed to reload crashed the session.** (the lead's browser check of the hardened
  page, 2026-12-29) Flet compares a grid that returns to the page with the tiles it left with, and freezes a new tile
  whose key matches an old one, so its entrance animation raised. The page now builds a new grid each time the contacts
  come back.
- **F13. Three things worked in the simulated browser and failed in a real one.** (browser checks beside passing tests,
  2026-12-29) A selection set and cleared in one frame never applies, a message that is showing ignores a new margin,
  and a message's margin is dropped unless its floating behaviour is set on the message rather than in the theme. Check
  focus, selection and messages in a real browser.
- **F14. The database looks past punctuation and emoji when it sorts, but not past a currency sign,** (queries against
  the development container, 2026-12-29) which sorts before the digits. This refines FND.F10, and `frontend/filing.py`
  follows it.
