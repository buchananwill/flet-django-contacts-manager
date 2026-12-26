# Postgres safety and correctness

The `postgres-safety` rules for access control, concurrency, function semantics, logic and data, and hot-path
performance. Where one rule is implemented both in SQL and in the client (a text ordering, a validation), the two must
agree on a traced real input: that is `SF.R20 implementations-agree`.

## Access control

- **[PG.R11 no-open-private-policy]** Never write a policy `using (true)` on a table that holds private or per-user
  data.
- **[PG.R12 no-caller-controlled-predicate]** Never let a policy predicate trust a column the caller can set.
- **[PG.R13 with-check-on-writes]** Give every insert and update policy a `with check`, so no caller writes a row it
  could not read.
- **[PG.R14 invoker-returns-expected-rows]** Check that a `security invoker` view or function returns, under RLS, the
  rows the spec expects for each role that calls it.
- **[PG.R15 definer-returns-only-visible]** Return from a `security definer` function only what its caller may see,
  including inside a `jsonb` aggregate no policy inspects.
- **[PG.R16 no-unnamed-anon-grants]** On Supabase, grant nothing to `anon` that the spec does not name as a public read.
- **[PG.R17 format-dynamic-sql]** Build dynamic SQL with `format()` and `%I` / `%L`, or pass values with `using`;
  never concatenate input into a statement.

## Concurrency

- **[PG.R18 lock-check-then-write]** Close the gap between a check (`exists`, a version compare, a count) and the
  write that depends on it with an advisory lock, `for update` or a constraint.
- **[PG.R19 consistent-lock-order]** Take locks in one order on every path; the project's own rules say which lock
  comes first.
- **[PG.R20 minimal-lock-scope]** Hold a lock over no work it does not need to cover, such as a large read or an
  unbounded loop.
- **[PG.R21 short-ddl-lock-holds]** Order a migration so that a strong-lock statement (`alter table`, a
  non-concurrent `create index`, a validated constraint, `drop`) holds its lock over as little of the transaction as
  the migration allows.

## Function semantics

- **[PG.R22 honest-volatility]** Never mark `stable` or `immutable` a function that writes, reads state that changes
  between calls, or calls a volatile function.
- **[PG.R23 no-set-return-assumptions]** Never assume that a `returns setof` or `returns table` function yields a
  single row or a particular order.
- **[PG.R24 no-continuing-exception-block]** Never catch a refusal or a constraint violation in an `exception` block
  and carry on, leaving an action partly committed.

## Logic and data

- **[PG.R25 null-safe-comparisons]** Never compare with `= null`, and never write `not in` over a subquery that can
  yield `NULL`.
- **[PG.R26 deliberate-count-form]** Count rows with `count(*)` and non-null values with `count(col)`, choosing the
  one the spec means.
- **[PG.R27 coalesce-empty-aggregates]** Coalesce `sum`, `max`, `array_agg` and `jsonb_agg` wherever they can run over
  zero rows.
- **[PG.R28 explicit-order-by]** Order with `order by` every result whose order matters, inside `array_agg`,
  `jsonb_agg` and `string_agg` too, at the outermost query that needs the order.
- **[PG.R29 unique-final-order-key]** End every ordering that matters in a unique key.
- **[PG.R30 range-bound-semantics]** Treat an `int4range` as `[lower, upper)`, and handle an unbounded end, where
  `upper()` is `NULL`, with `upper_inf`.
- **[PG.R31 precise-numeric-to-client]** Send a `numeric` or `bigint` that can exceed 2^53 to the client as text.
- **[PG.R32 no-truncating-division]** Never divide integers where the spec needs a fractional result; cast to
  `numeric` first.
- **[PG.R33 refuse-numeric-nan]** Refuse or handle `'NaN'::numeric` in every numeric input that is compared or
  sorted.
- **[PG.R34 jsonb-typeof-before-cast]** Check `jsonb_typeof` before casting a value read with `->>`, and treat a
  missing key, which yields `NULL`, as the spec requires.
- **[PG.R35 deliberate-fk-delete-rule]** Give every foreign key a deliberately chosen `on delete` rule, consistent with
  how the project keeps history.
- **[PG.R36 index-fk-columns]** Index a foreign-key column on a table that is deleted from or joined on.

## Hot paths

- **[PG.R37 set-based-not-looped]** Never run a query inside a loop over another query's results where one set-based
  statement would do.
- **[PG.R38 index-hot-filters]** Support every filter and join on a hot path with an index.

### [PG.R18 lock-check-then-write]

Under READ COMMITTED, two transactions can both pass the check before either writes. The gap closes only with a lock
both take, a row lock on what the check read, or a constraint that refuses the second write.

### [PG.R19 consistent-lock-order]

Two paths that take the same locks in opposite orders deadlock: a request holds lock A and waits on a table while a
migration holds that table and waits on lock A. A concurrency finding names its interleaving like that.

### [PG.R20 minimal-lock-scope]

A lock held across work it does not need serializes every caller behind it for the length of that work.

### [PG.R21 short-ddl-lock-holds]

`alter table`, a non-concurrent `create index`, adding a constraint with validation, and `drop` take strong locks that
last for the rest of the migration's transaction, so every statement after them runs with every reader and writer of
that table blocked.

### [PG.R22 honest-volatility]

The planner caches and reorders calls to `stable` and `immutable` functions, so one that writes or reads changing state
returns stale or skipped results. A read marked `volatile` without need loses plan caching, which is not a defect.

### [PG.R24 no-continuing-exception-block]

A `begin ... exception when others` block rolls back only its own sub-block. Writes the function made before it survive,
so a handler that catches a refusal and continues commits part of an action.

### [PG.R25 null-safe-comparisons]

`x = null` is never true. `x not in (select ...)` is never true when the subquery yields a `NULL`, so the filter
silently returns nothing.

### [PG.R27 coalesce-empty-aggregates]

Over zero rows these aggregates return `NULL`, not `0` or an empty array, and a client that parses an array receives
`null`.

### [PG.R28 explicit-order-by]

No order is guaranteed without `order by`, and an `order by` in a subquery is not preserved by the outer query. An
aggregate's order is its own `order by` inside the call.

### [PG.R31 precise-numeric-to-client]

A `numeric` reaches the client as a JSON number or a string depending on the path, and a client that reads numbers as
doubles, as JavaScript does, cannot represent every integer past 2^53, so two distinct values arrive as one.

### [PG.R33 refuse-numeric-nan]

`'NaN'::numeric` compares equal to itself and sorts above every number, so one `NaN` input takes the top of every
ranking it enters.

### [PG.R38 index-hot-filters]

Where the brief permits catalogue queries, `explain` the statement; otherwise reason from the indexes the change and its
migrations define, and say so.
