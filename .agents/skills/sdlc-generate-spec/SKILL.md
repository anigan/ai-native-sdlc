---
name: sdlc-generate-spec
description: "Turn accepted intent into a design with testable requirements and policy decisions."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first.

1. Run python -m sdlc check ID --through intent. Read the product outcome, relevant code and current policy sources. Document provenance and any missing standard.
2. In spec.md start each criterion on its own line with "- AC-1: " and a concrete observable outcome. Include a failure case, compatibility, data ownership, UX and recovery. Compare at least one alternative.
3. Map calls and data crossing region, identity, storage or model boundaries. Reclassify understated risk and return for fresh approval. Use sdlc-threat-model for elevated work.
4. Name policy conflicts, the relevant owner and required resolution. Never guess. Raise every question with python -m sdlc ask ID --stage STAGE --kind question --text "...", and anything you would otherwise assume with --kind assumption. Stop until a person settles them. Use the earliest stage the answer could change. Cite settled Q numbers in spec.md, then run python -m sdlc declare ID design. Return specification, threat evidence and outstanding decisions.
