---
title: "Ruleset Registry"
type: technical-reference
area: meta
status: active
date: 2026-12-26
---

# Ruleset Registry

Every skill whose rules carry citable serials. A rule's id is `{CODE}.R{n}`, and it is always cited with its label.
`python .claude/scripts/journal.py show <id>` prints a rule, `rules <CODE>` lists a ruleset, and `verify --rules` checks
every ruleset below.

Rows are only ever added, and a ruleset code may not repeat an arc code in [the arc registry](./arc-registry.md). Every
path is relative to the repository root, and every scope is `project`: a ruleset outside the repository would not exist
in another clone.

| Code | Skill | Scope | Path |
|---|---|---|---|
| LE | low-entropy-design | project | .claude/skills/low-entropy-design |
| SF | spec-fidelity | project | .claude/skills/spec-fidelity |
| PG | postgres-safety | project | .claude/skills/postgres-safety |
