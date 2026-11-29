---
id: DATA-075
title: Generated 2002/2007 charts almost never encode Option-to-SOP/BLP branches
status: open
priority: High
milestone: 34b
created-at: 2026-11-28
resolved-at: null
closed-at: null
tags:
- chart-generator
- data-quality
- option
- provenance
links: []
commits: []
---

## Description

GitHub issue: [#351](https://github.com/rtulloh/bowl_bound/issues/351).

The owner observed that the generated 2002/2007 PBP cohorts have almost no reachable SOP or BLP cells. A release-manifest inventory on 2026-11-29 found **zero of 55 generated 2002 offenses and one of 116 generated 2007 offenses** (Florida, with 3 SOP and 2 BLP cells) containing either token. The apparent 7-cell Miami chart is `seasons/2002/miami-florida`, a developer PDF-imported chart, not a generated release member; `seasons/2002/miami` is the generated Miami entry and has none. SOP/BLP are legal only in offensive play 5 (Option), where the chart redirects to Sprint Out (play 7) or Boot-leg (play 8). The generator computes option_rates from called_family == 5 and resolved_family 7/8, but most source games apparently do not expose the called family or the resolved branch. As a result Option charts behave as ordinary runs and the distinctive Bowl Bound branch is effectively missing. This ticket is related to, but narrower than, DATA-072 (#344): it tracks the Option branch specifically and its release-qualified presence in the generated cohorts.

Preserve the published 2002/2007 cohort and its reviewed defense expectations until a replacement cohort is prospectively qualified. Do not fabricate SOP/BLP rates from unrelated plays, modern priors or fictional sample bytes. Keep the PBP special-teams path unchanged. Historical fit claims must match the evidence actually used.

## Resolution / verification

- Audit the 2002 and 2007 source games for Option calls, resolved SOP/BLP branches, unknown called families and unknown resolved families; publish a concise per-season and per-team availability table plus the exact source fields used.
- Define and implement the smallest correct generator change so measurable Option-to-SOP/BLP rates are encoded in play 5 with legal row allocation, penalties, fumbles and ordinary numeric mass preserved; record requested and represented mass in the receipt.
- Declare and test the policy for teams whose source cannot distinguish the branch. Any prior or pooling must be named, bounded and visible; no silent default that makes every Option a run.
- Add synthetic tests that fail before the change for measurable SOP/BLP, true zero/unknown branch, interaction with penalties and fumbles, and no mass leakage outside play 5.
- Regenerate only the affected cohort through a reviewed candidate, run the mandatory chart calibration and scoped audits, and confirm every shipped Option column has coherent source-supported SOP/BLP or an explicitly disclosed absence.
- Run focused tests, lint/format, catalog audit, real-engine season smoke and the full upstream regression before committing or publishing replacement charts; record commit references and any remaining historical-fit limitations.

## Comments

--- 2026-11-28 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.
