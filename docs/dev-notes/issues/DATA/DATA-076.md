---
id: DATA-076
title: Hosted browser serves stale pre-Option-floor chart bundle
status: closed
priority: High
milestone: 34b
created-at: 2026-11-29
resolved-at: 2026-11-29
closed-at: 2026-11-29
tags:
- browser
- release
- reproduced
links: []
commits:
- 50a3e54
- 8a5075b
---

## Description

GitHub issue: [#352](https://github.com/rtulloh/bowl_bound/issues/352).

The owner opened the live hosted game at https://rtulloh.github.io/bowl_bound/ and selected 2007 Arkansas State and 2007 Air Force. The Option 5 column showed no SOP/BLP cells, despite main containing those owner-directed floor cells. Both live browser and season-playtest manifests still point to python.zip SHA-256 746ae269e4c2bc5ff2a2f8e976cabee4aa991db74ffa17b1c30bfe0ef235df1f from gh-pages commit ef2f4cf, built from v1.1.2 source e612ffd. That archive predates DATA-075. The deployment process rebuilt neither hosted archive after the chart change and had no check that a staged bundle matched current release pins or the required Option floor. Paydirt consultation: reviewed scripts/build_browser_spike.py and scripts/audit_browser_spike_runtime.mjs; only the bundle/manifest audit idea was reused.

## Resolution / verification

- Add a hosted-bundle verifier that checks the archive digest and inventory against release/manifest.json and requires at least one reachable SOP and BLP in every generated Option column.
- Add synthetic regressions that accept a current bundle and reject stale chart bytes or a missing Option floor.
- Document that chart changes require rebuilding and verifying both hosted bundle paths before deployment.
- Rebuild the current release bundle, replace both gh-pages python.zip/manifest.json pairs, and verify the live archives contain SOP/BLP for 2007 Arkansas State and Air Force.

## Comments

--- 2026-11-29 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.

--- 2026-11-29 — hosted bundle repaired ---

The hosted verifier now rejects an archive that diverges from the current
`release/manifest.json` pins or omits SOP/BLP from a generated Option column.
Focused bundle tests pass 9/9; bundle, issue-tracker and release-package suites
pass 100/100; repository Ruff lint, format and `pip check` pass.

The current release bundle was rebuilt from `main` with 1,082 assets and
verified across all 181 generated Option columns. `python.zip` SHA-256 is
`5411f322503a435f81b8b0e7b4480d5c487a77879c4fcd48b3b6c5d5da3b451d`.
Real-browser smoke on the staged Pages tree rendered the Arkansas State Option
column with both SOP and BLP.

GitHub Pages commit `8a5075b8b7325905461047426fd5ed768657ffaf` replaced the
root and season-playtest archive/manifest pairs. GitHub reports the deployment
`built`. Both live manifests now report the new hash, and both downloaded
archives contain:

- `2007/arkansas-state`: SOP at CSV row 10, BLP at row 18.
- `2007/air-force`: BLP at row 18, SOP at row 19.

--- 2026-11-29 — owner play-test confirmation ---

Play-test confirmation: the owner reloaded the live site and confirmed that
both 2007 Arkansas State and 2007 Air Force now show SOP and BLP in the Option
column.
