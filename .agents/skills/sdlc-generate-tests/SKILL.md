---
name: sdlc-generate-tests
description: "Verifies a built revision against every acceptance criterion and failure case. Use when a tracked change is at the test stage, or when asked to prove that a candidate works."
---

Use repository-root commands. Replace ID with the change ID. Work in artifacts/ID/ for evidence. If the project has no sdlc/ folder, stop and use sdlc-setup first. Where python3 is not a command, such as on Windows, use python.

1. Confirm build.md and build.json identify the candidate. Compare checked-out source to that revision. Verify the source has no additional product edits. Use an isolated test environment.
2. Cover each acceptance ID, including denied access, boundary values and relevant failure recovery. For UI changes compare the rendered state against the agreed design. Preserve previous regression tests.
3. Run documented commands. Capture actual pass, fail, skip counts and a sanitized run link in tests.md. Distinguish environment errors and unexercised paths from passes.
4. Set test.json revision and run. Map every acceptance ID to its test name or result link in acceptance. Set passed to true only after all required checks actually pass. Return failures for correction.
