---
title: "Arc Code Registry"
type: technical-reference
area: meta
status: active
date: 2026-12-26
---

# Arc Code Registry

Every journal arc's project-wide code. Rows are only ever added: a closed arc keeps its row, so its code is never
reissued. A new arc claims its code with `journal.py claim`, which merges the row into `main` before the arc's first
journal opens.

| Code | Slug | Directory | Claimed | Status |
|---|---|---|---|---|
| FND | foundation | tooling | 2026-12-26 | active |
