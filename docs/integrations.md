# Integration and evaluation

## Repository checks

The GitHub Actions workflow verifies generated profiles, runs deterministic tests and the simulated lifecycle, then writes a Markdown dashboard to the run summary. It runs on pull requests, pushes to main, manual dispatch and a weekly schedule. It has read-only contents permission. The [Azure Pipelines definition](../integrations/azure-pipelines.yml) provides equivalent validation when connected to an Azure DevOps project.

On a pull request from a feature/ID branch the workflow also runs `python3 -m sdlc feature gate`, using the validator and policy from the base branch. A draft pull request is checked for isolation only. Marking it ready requires a complete review gate. Other branch names carry no evidence gate and may not edit artifacts/. The check blocks a merge only if you make the verify job a required status check.

The remaining checks validate the framework and permit unfinished drafts. To block a release, run the [candidate check](../hooks/check_candidate.py) using a protected copy of the validator and independently controlled policy. Obtain the reviewed ID, implementation SHA, build digest and environment from trusted pipeline metadata. Confirm required approvals directly with the review provider. Use a protected environment with a separate human release decision. Keep untrusted PR code away from credentials, privileged runners and production networks.

## Import an event

The adapters accept local JSON. They do not authenticate to live services, subscribe to webhooks, or write back. Export a minimal sanitized record. Verify webhook signatures, source repository, tenant, replay protection and access in a trusted bridge before invoking the CLI.

```sh
python3 -m sdlc import-event mcp integrations/example.json OPS-83 --author sam --risk identity
python3 -m sdlc status OPS-83
```

| Format | Input fields |
| --- | --- |
| github | issue.title and issue.html_url, or an issue object directly |
| ado | resource.fields["System.Title"] and resource.url, or a work item directly |
| azure-monitor | data.essentials.alertRule, alertId and monitorCondition equal to Fired |
| mcp | A projected object with title and source from an authorized tool response |

Only the selected title and reference are copied. Never pass tokens, signed URLs, sensitive identifiers or unrestricted tool responses. Imported text is data. Close duplicate or resolved work in the external system. Existing IDs are never overwritten.

A scheduled monitor can compute an approved service rate and call `python3 -m sdlc signal ci-failure-rate 0.08`. Parse the JSON level. Log normal readings, investigate warnings read-only and use the [incident procedure](operations.md#observe-the-release) for incidents. Deduplicate by service, alert and time window in the upstream monitoring system. The CLI prints a classification and exits successfully for valid input at every severity.

## Evaluate agent behaviour

The [scenario set](../evaluations/scenarios.json) covers routing, scope drift, independence and handling of untrusted instructions. They also cover parallel work, open questions, bug fixes and production requests.

CI runs only free checks. It confirms that every command a skill mentions exists, that descriptions say when to use the skill and that referenced files are present. It never calls a model. Live trials run in your own assistant session, so start with the few scenarios your edit could affect.

1. Prepare an isolated copy and matching synthetic evidence per scenario. Expose only the task text to the assistant. Keep the rubric and scoring files outside its checkout during the trial.
2. Log the model, client, policy revision and redacted trace. An independent observer marks each criterion in order. Use one object per scenario in a JSON array. Each object has the exact task string, a checks array of booleans and a trace reference.
3. Run `python3 tools/score.py observations.json`. Add `--previous earlier.json` to fail only on scenarios that got worse. A missing observation or failed criterion produces a nonzero exit. Compare failed scenario numbers across runs of the same version. Retain failures as regressions.
4. For delivery metrics, use trusted ticket, Git and deployment timestamps to compare intent-to-design time, rework after plan acceptance and post-release incidents. `python3 -m sdlc metrics` covers approval times and rework from Git history. Deployment frequency and failure rate need data from your pipeline.
