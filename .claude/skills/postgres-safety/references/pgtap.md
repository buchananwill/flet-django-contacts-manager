# pgTAP coverage

The `postgres-safety` rules for the database tests, written in pgTAP or in whatever the project tests its database with,
and for the client's integration tests of it. The language-agnostic test rules apply here as they do anywhere and are
not restated: every logic path and every spec decision with observable behaviour has a test (`SF.R15
test-every-logic-path`), a test can fail on the previous function body (`SF.R17 tests-can-fail`), and an ordering test
inserts in the wrong order (`SF.R19 ordering-tests-misorder-inputs`). A count of functions or grants is `PG.R3
catalogue-tracks-grants`.

- **[PG.R39 test-every-refusal]** Trigger, in a test, every refusal a changed function can raise, including the null
  and empty variants of each argument.
- **[PG.R40 test-policies-both-ways]** Test every RLS policy and grant both ways: a role that may, and a role that may
  not.
- **[PG.R41 integration-test-new-functions]** Cover the client's call of every new function at least once in an
  integration test.

### [PG.R40 test-policies-both-ways]

A positive test alone passes when the policy admits everyone; a negative test alone passes when it admits no one.
