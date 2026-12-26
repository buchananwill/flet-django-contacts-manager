# Contacts Manager

A contacts manager. The suggested stack is Flet, Django and Postgres. No application code exists yet.

## Agent harness

The skills, agents, hooks and scripts under `.claude/`, and `notes/_schema.md`, are vendored from
[agentic-sporran](https://github.com/buchananwill/agentic-sporran) as ordinary committed files, so a clone works without
that repository. The notes tooling needs Python 3.12 or later and PyYAML.

With agentic-sporran checked out as a sibling directory:

- `python ../agentic-sporran/sporran.py check .` reports problems with the vendored files.
- `python ../agentic-sporran/sporran.py sync .` updates them.
