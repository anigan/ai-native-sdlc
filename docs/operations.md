# Operator guide

## Choose the scope

Keep one change per directory under artifacts/ and one branch per change. Start it with `python3 -m sdlc feature start` as described in [parallel features](parallel-and-factory.md). Use an uppercase ID such as PAY-42. Treat change.json as the index. Keep the authoritative ticket or incident reference in source. Use a stable handle for author. In a public project use only publishable content, including in logs and URLs.

Use one or more --risk flags from [gates.json](../policies/gates.json). Use routine alone only if no elevated category applies. A change involving identity, personal data, cross-region movement, privilege, production infrastructure or AI tools needs additional review. Reclassify the change whenever its scope expands.

## Complete one stage at a time

Run `python3 -m sdlc status PAY-42`. A draft reports the first incomplete requirement. Fill the generated Markdown sections without changing their headings. Resolve every [TODO]. TBD, FIXME and upper-case UNKNOWN also count as unfinished. State the reason when a section is inapplicable. The validator checks structure. Reviewers judge accuracy and adequacy.

At design, put one criterion per line in spec.md. Keep IDs unique.

```md
- AC-1: A tenant sees only its own failed deliveries.
- AC-2: An invalid filter returns HTTP 400 without exposing a payload.
```

For elevated work complete threat-model.md before review. At plan, specify the exact paths, commands, expected outcomes and rollback steps. On a feature branch also list the product files or directories in scope.json. The plan approval covers that list and the branch check enforces it. Before product changes require a successful exit from the following command.

```sh
python3 -m sdlc check PAY-42 --through plan
```

## Settle questions and assumptions

A change in status clarify lists open items. The requester or another person who knows the answer replies with `python3 -m sdlc answer ID Q-1 --by HANDLE --text "..."`, or `--confirm` to accept an assumption as written. Use `--replace` to change an answer. Agents may run ask and declare, never answer. The tool refuses the sdlc role names, but like every receipt here an answer is not authenticated.

Before a gate opens, the drafter runs `python3 -m sdlc declare ID STAGE` to state that nothing is left to ask. Every answer must be cited by its Q number in that stage's document. Answering after the build clears the build revision, because the answer may change the code.

## Link decisions

When status is awaiting, the output lists the outstanding roles and a digest. An authorized human reviews the exact evidence, makes the decision in the authoritative system and links that decision. Provide the digest that was reviewed. Never have an agent impersonate a reviewer.

```sh
python3 -m sdlc record PAY-42 intent --role product --by casey --reference "reviews/83/decision/7" --digest REVIEWED_SHA256
```

Replace the example identity, reference and digest. Record only an actual acceptance. For rejection, keep the decision in the external review, revise the artifact and repeat. A revoked acceptance requires external blocking and removal of its receipt by a trusted maintainer through review.

Routine gates require product at intent and design, engineering at plan, code-owner at review and release-manager at release. Elevated work adds security at design and review and tech-lead at plan. Actors must be distinct within each gate. The author and, once known, implementer cannot sign their own gates. Stable handles are compared case-insensitively.

Each receipt is bound to the stage, accumulated documents and JSON evidence, prior decisions, change metadata, workflow and gate policy. Old receipts remain in history. Protect policy, validator, templates, agent instructions and receipts with independent ownership. A hash proves consistency only. A contributor with write access can fabricate a local receipt. Validate live approval state, authority, scope, expiry and revocation separately.

## Identify the candidate

Commit product work before collecting final evidence. Keep subsequent evidence-only commits in artifacts/. Use the full implementation SHA in the revision field of each generated JSON record. Never execute product code or package build inputs from artifacts/.

| Record | Fields beyond revision |
| --- | --- |
| build.json | implementer handle |
| test.json | passed as boolean true, run reference and acceptance map such as {"AC-1":"test_scope","AC-2":"test_bad"} |
| review.json | reviewer handle and integer open_blockers equal to zero |
| release.json | environment name and rollback_test run reference |
| observe.json | deployment reference, metric, fractional value and follow_up when required |

Document the actual verification in the matching Markdown files. If product code changes, record a new build and rerun verification and review. Test results from another SHA fail the gate.

For a committed candidate, the following commands illustrate an evidence check and a stronger Git comparison. Substitute the real SHA and target.

```sh
python3 -m sdlc check PAY-42 --through review --revision FULL_COMMIT_SHA
python3 hooks/check_candidate.py PAY-42 --through release --revision FULL_COMMIT_SHA --environment staging
```

The second command expects the candidate to be the only product code present. With several features in progress, add `--base origin/main` on a feature branch or `--landed` on main. These allow other landed changes and still refuse any edit nobody reviewed.

Both commands exit nonzero on missing evidence. The hook also requires a clean Git root, a reachable candidate ancestor and zero tracked differences outside artifacts/. Use full history and a clean, isolated runner. Ignored files and untracked build inputs must be excluded from the build. Verify the deployed artifact digest in trusted CI. Invoke the check explicitly, as no local Git hook is installed.

## Observe the release

After an externally authorized deployment, compare rates over comparable windows with enough traffic. Example defaults classify error rates from 1% as warnings and from 3% as incidents. Calibrate [thresholds](../policies/gates.json) to the service. Use 0.04 for four percent.

```sh
python3 -m sdlc signal error-rate 0.04 --new-id FIX-43 --author oncall --source alert/83 --risk identity
```

This opens a bug fix, so it needs a locked failing test. For a trend with no fixed limit, save at least 28 comparable readings, oldest first, and run `python3 -m sdlc drift FILE`. The baseline is every reading except the last eight.

| Tier | Meaning | Agent may |
| --- | --- | --- |
| normal, log | Within the usual spread | Note it |
| diagnose | Beyond 2 sigma, or a sustained shift | Investigate read-only |
| propose | Latest reading beyond 3 sigma | Draft a corrective change |

Complete FIX-43/incident.md and FIX-43/intent.md under artifacts/. Record FIX-43 in the originating observe.json follow_up. Warnings require an investigation reference. Incidents require a separate, filled intent. Complete means the evidence chain is present. Incident resolution still belongs to the on-call owner. Add a regression and confirm recovery with fresh telemetry.
