---
name: postgres-safety
description: >
  Postgres safety and correctness rules, on Supabase or plain Postgres: frozen migrations, PUBLIC execute revoked by
  name, search_path = '', explicit authorization in security definer, row-level security, additive migrations for
  deployed clients, bounded batches, access control, concurrency, function semantics, null and ordering pitfalls, hot
  paths and database test coverage. Use whenever you write, edit, plan or review any migration, SQL function, RLS
  policy, grant or database test, or a change to a database function's contract with a client. Every rule carries a
  citable serial (PG.R<n>).
---

# Postgres Safety

The rules for a project's database layer: Postgres, on Supabase or not. Each rule is cited as `PG.R<n> <label>`; `python
.claude/scripts/journal.py show PG.R<n> --why` prints a rule with its reasons. The ten standing rules below are settled
decisions: a spec amends one only by saying so explicitly. Load `supabase:supabase-postgres-best-practices` as well
where the project has it; where it conflicts with a rule here, the rule here wins. A project skill that contradicts a
rule here wins in that project.

| When your change… | Read |
|---|---|
| writes a policy, a grant, a lock, a function body, a query or dynamic SQL | [references/postgres.md](references/postgres.md) |
| adds or changes a function, policy, grant or refusal, or a database test | [references/pgtap.md](references/pgtap.md) |

## Standing rules

- **[PG.R1 frozen-migrations]** Never edit a migration file once a later migration exists in the project's migration
  folder; put the change in a new file, and keep a redefined function's signature unless the spec changes it.
- **[PG.R2 revoke-public-execute]** Revoke PUBLIC's execute by name, in the same file, on every function a migration
  creates or replaces, then grant execute explicitly to the roles that need it and to no others.
- **[PG.R3 catalogue-tracks-grants]** Where the project keeps a catalogue test (one that lists the database's functions
  and grants), update it with every new function and grant.
  - On Supabase, name in its allowlist every function exposed to `authenticated` or `anon`.
- **[PG.R4 empty-search-path]** Set `search_path = ''` on every function, and schema-qualify every relation,
  function, type and operator inside it (`public.`, `private.`, `pg_catalog.` where ambiguity matters, and on Supabase
  `auth.`).
- **[PG.R5 definer-authorizes-explicitly]** Check the caller in every `security definer` function (identity, role,
  ownership, the validity of whatever grants the access, as the spec requires) before it reads or writes anything the
  caller could not reach under RLS.
- **[PG.R6 rls-on-exposed-tables]** Enable row-level security on every table a client role can reach, with policies
  matching the spec.
  - A client role is, on Supabase, `anon` or `authenticated`; on plain Postgres, a role that an end user's own
    connection runs as. An application server's own login role is not one.
  - Whether a client role writes a table directly or only through functions is the project's choice.
  - A schema the project keeps private is never granted to a client role.
- **[PG.R7 additive-migrations]** Keep every migration compatible with the previously deployed client, which runs
  against the new schema until it is replaced.
  - No dropped or renamed column, function, argument or return key that the current client calls or parses.
  - No new required argument without a default.
  - A new refusal on a path the old client calls reaches a client that does not know it; the spec must accept that.
  - A key added to a returned `jsonb` is tolerated only where the client's parse strips or ignores unknown keys.
- **[PG.R8 bounded-batches]** Validate the type and shape of a `jsonb` array or array argument, and cap its length at
  the limit the spec or the project sets, refusing a batch that fails either.
- **[PG.R9 current-generated-types]** Where the project generates client types from the schema, regenerate them in the
  change that alters a function signature or a table shape.
- **[PG.R10 refusals-known-to-client]** Make the client handle every refusal a changed function can raise.
  - How a refusal is encoded is the project's choice.
  - A refusal that means the client acted on stale data makes the client refetch that data.

## Reasons

### [PG.R2 revoke-public-execute]

Postgres grants execute on a new function to PUBLIC. A global `alter default privileges ... revoke execute on functions
from public` removes that grant from functions created later; the per-schema form cannot remove the built-in grant. The
rule still revokes by name, because a migration should not depend on a setting made elsewhere.

### [PG.R4 empty-search-path]

With `search_path = ''`, an unqualified name inside the function fails at call time, where a test sees it. Without the
setting, the name resolves through a path the caller controls.

### [PG.R5 definer-authorizes-explicitly]

A `security definer` function runs with its owner's rights and bypasses RLS, so its own check is the only access
control on what it touches. A missing check, or one the caller can bypass, exposes every row the owner can reach.

### [PG.R7 additive-migrations]

A release that migrates the database before it replaces the client leaves a window in which the previous client calls
the new schema. A change that breaks that client's calls or parses breaks every open session in that window.
