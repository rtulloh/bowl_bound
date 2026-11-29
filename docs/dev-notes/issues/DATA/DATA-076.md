---
id: DATA-076
title: Hosted browser serves stale pre-Option-floor chart bundle
status: open
priority: High
milestone: 34b
created-at: 2026-11-29
resolved-at: null
closed-at: null
tags:
- browser
- release
- reproduced
links: []
commits: []
---

## Description

The owner opened the live hosted game at https://rtulloh.github.io/bowl_bound/ and selected 2007 Arkansas State and 2007 Air Force. The Option 5 column showed no SOP/BLP cells, despite main containing those owner-directed floor cells. Both live browser and season-playtest manifests still point to python.zip SHA-256 746ae269e4c2bc5ff2a2f8e976cabee4aa991db74ffa17b1c30bfe0ef235df1f from gh-pages commit ef2f4cf, built from v1.1.2 source e612ffd. That archive predates DATA-075. The deployment process rebuilt neither hosted archive after the chart change and had no check that a staged bundle matched current release pins or the required Option floor. Paydirt consultation: reviewed scripts/build_browser_spike.py and scripts/audit_browser_spike_runtime.mjs; only the bundle/manifest audit idea was reused.

## Resolution / verification

- Add a hosted-bundle verifier that checks the archive digest and inventory against release/manifest.json and requires at least one reachable SOP and BLP in every generated Option column.
- Add synthetic regressions that accept a current bundle and reject stale chart bytes or a missing Option floor.
- Document that chart changes require rebuilding and verifying both hosted bundle paths before deployment.
- Rebuild the current release bundle, replace both gh-pages python.zip/manifest.json pairs, and verify the live archives contain SOP/BLP for 2007 Arkansas State and Air Force.

## Comments

--- 2026-11-29 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.
