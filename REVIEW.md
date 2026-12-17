# Review a change

Identify the comparison base, exact implementation commit, change ID and independent reviewer. Trace each requirement to the changed path and observable test result.

1. Check correctness, compatibility, migrations, concurrency, failure paths and rollback behaviour.
2. Review the [control checklist](policies/controls.md) against data flow and privileges. Look for changes to authorization scope and telemetry.
3. Compare the diff to the approved plan. Flag unrelated files, hidden policy edits, removed assertions, untested requirements or unsupported claims.
4. Reproduce relevant checks from a clean, isolated checkout. Record what was checked, including gaps.

A **blocker** prevents safe release, violates a required control or acceptance criterion, or leaves required evidence unverifiable. Give the path, effect, reproduction or evidence, and resolution. Count unresolved blockers in review.json. A **suggestion** is optional. Limit cosmetic notes to three and omit output already covered by a linter.

The author and implementer cannot be the independent reviewer. A review report is advisory. An authorized owner decides whether to accept the candidate.
