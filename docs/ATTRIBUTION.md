# Source and License Attribution

Bowl Bound is an independent project. It has **no runtime dependency** on the Paydirt
repository. Paydirt ideas or components may be reused selectively, but only by copying a
small, attributed component after verifying it fits Bowl Bound (see
[project plan](dev-notes/project-plan.md), "Decision gates").

## Paydirt

| Field | Value |
| --- | --- |
| Project | Paydirt (Python simulation of the Paydirt football board game) |
| Author / copyright holder | rtulloh |
| Repository | `git@github.com:rtulloh/paydirt.git` |
| License | MIT, Copyright (c) 2026 rtulloh |
| Reference commit at Bowl Bound initialization | `bfaf841` (Paydirt v1.9.2) |

Guidance in `AGENTS.md` and the project plan was adapted from Paydirt's development
guidance, with Paydirt-specific NFL, Excel-import, release, and full-season requirements
replaced by Bowl Bound rules, PDF-import, and privacy requirements.

### Copied-component register

Paydirt web components were adapted into Bowl Bound in Milestone 10. Record every copied
or adapted component here in the same commit that introduces it. The commit column is the
Paydirt checkout the files were read from (`bfaf841`); the last commit that touched the
adapted files there was `c3712a6`.

| Bowl Bound path | Paydirt source path | Paydirt commit | Modifications |
| --- | --- | --- | --- |
| `frontend/src/components/FootballField.jsx` | `paydirt-web/frontend/src/components/Field/FootballField.jsx` | `bfaf841` | Rewritten to draw engine-supplied orientation and coordinates only; removed quarter/possession/first-down math and Paydirt team colors |
| `frontend/src/components/Scoreboard.jsx` | `paydirt-web/frontend/src/components/Scoreboard/Scoreboard.tsx` | `bfaf841` | Converted to JSX; shows only engine strings; no clock, score or timeouts yet |
| `frontend/src/components/PlaySelector.jsx` | `.../Plays/OffensePlays.jsx`, `.../Plays/DefensePlays.jsx` | `bfaf841` | Merged into one component; keys and labels come from the backend; Paydirt play names and keyboard shortcuts removed |
| `frontend/vite.config.js`, `frontend/tailwind.config.js`, `frontend/postcss.config.js`, `frontend/src/styles/index.css`, `frontend/src/main.jsx` | same names under `paydirt-web/frontend/` | `bfaf841` | Trimmed to the Milestone 10 demo; Paydirt fonts, colors, websocket proxy and animations removed |
| `frontend/playwright.config.js` | `paydirt-web/frontend/playwright.config.js` | `bfaf841` | Serves the production build from the Bowl Bound API over synthetic teams |
| `frontend/src/components/CoinToss.jsx` | `paydirt-web/frontend/src/components/Game/CoinToss.jsx` | local reference checkout | Coin appearance only; removed browser randomness, heads/tails outcome rules, CPU choices and possession calculation; engine winner/choices remain authoritative |
| `bowl_bound/coaching.py` | `paydirt/computer_ai.py` | `bfaf8410cb586149f06f98bf98ecca572cae360d` | Adapted balanced/situational mixture, independent coaching randomness and legal fallback ideas; independent public-observation implementation, no coupled engine class, NFL restrictions or chart analysis |

Milestone 46 adapts Paydirt's worker bootstrap pattern from
`paydirt-web/frontend/src/runtime/python.worker.js` at `3ac20be`. Bowl Bound
uses a self-hosted Pyodide runtime, its own operation registry and save codec,
and a separate IndexedDB game library. See the
[milestone notes](dev-notes/milestone-46.md) for the other design references.

The Milestone 20 concealed simultaneous-call flow also follows Paydirt’s
`paydirt-web/frontend/src/components/Game/PlayingPhase.jsx` design at that checkout:
only the human role is selectable. Bowl Bound plans privately on the server rather
than sharing both selections with the browser. Colored dice are an independent
engine-metadata renderer; Paydirt dice distributions/display code were not copied.

Not copied: Paydirt's store, hooks, routes, play log, dice display and penalty handling.
The FastAPI adapter (`backend/`) and the engine session are new Bowl Bound code.

The original repository-local ticket workflow followed Paydirt’s per-ticket front
matter, generated index, and open/resolved/closed verification model. Local
tickets, creation/index scripts and their dedicated tests are retired;
[GitHub Issues](https://github.com/rtulloh/bowl_bound/issues) is now canonical,
following the [issue tracking guidance](issue-tracking.md). Canonical-milestone
ownership and explicit validation/play-test evidence remain required. No Paydirt
tickets, gameplay rules or runtime code are imported.

Milestone 18 save/resume follows the versioned JSON, local-team reference and browser
download/load workflow reviewed in `paydirt/save_game.py` and
`paydirt-web/backend/routes.py` at `bfaf841`. `bowl_bound/save_game.py` and the browser
SaveControls are independent implementations: a strict Bowl Bound command/dice
journal reconstructs pending procedures instead of copying NFL snapshot fields or
inferring pending scores from prose. No Paydirt code/package is loaded at runtime.

Paydirt is MIT-licensed, so its copyright and permission notice apply to the adapted
portions:

> MIT License
>
> Copyright (c) 2026 rtulloh
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this
> software and associated documentation files (the "Software"), to deal in the Software
> without restriction, including without limitation the rights to use, copy, modify,
> merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
> permit persons to whom the Software is furnished to do so, subject to the following
> conditions:
>
> The above copyright notice and this permission notice shall be included in all copies
> or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
> INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
> PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
> HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
> CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR
> THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Bowl Bound license

Original Bowl Bound code and documentation are licensed under the
[MIT License](../LICENSE), Copyright (c) 2026 rtulloh, selected by the owner
on 2026-10-28. Adapted Paydirt portions retain the notice above. The original
fictional sample charts have their separate CC0 dedication below. This code
license does not grant rights to third-party game text, names, charts or rosters,
and does not imply affiliation with or endorsement by any game publisher.

## Game and chart material

Rulebook text, historical team PDFs, converted team data, and rosters are private by
default. They are not covered by the Paydirt MIT license and are never committed unless
redistribution rights have been explicitly established. See [AGENTS.md](../AGENTS.md)
for the privacy policy.

### Historical charts and rosters

The original fictional samples and the generated selections below record the
current public-tracking scope and each cohort's distribution status. A
historical PDF filename containing "free" is not a license.
Historical PDFs, converted charts, provenance, verification expectations and
rosters remain private unless distribution rights and explicit current approval
are separately established. The code license grants no rights to that material.
Do not include private comparisons or chart-derived examples in public docs.

## Original public fictional teams

Cedar Valley and Harbor Tech (2007) are independently authored synthetic teams.
Their chart bundles, original fictional rosters and provenance are narrowly tracked under
[`seasons/2007/`](../seasons/README.md),
not derived from PDFs, historical charts, or Paydirt chart values. The generation
recipe in `bowl_bound/sample_teams.py` reproduces the charts byte-for-byte. The
existing fictional roster names were authored separately on 2026-10-27 and
approved for public tracking/release on 2026-10-29 (DEV-042). Their
`roster-sources.md` files record that no historical roster source was used. Original sample
content is dedicated under [CC0-1.0](../seasons/SAMPLE-LICENSE.md); all historical material
remains subject to its separate privacy and redistribution restrictions.

### Historical release-packaging direction (2026-10-26)

The owner directed on 2026-10-26 that the 2002 Ohio State and Miami (Florida)
teams remain unpublished in game packaging when GitHub release builds were
introduced. This superseded treating the earlier “marked free” statement as
permission to bundle them. Keep local charts intact but exclude both teams,
historical provenance and rosters from public release archives/runtime bundles.
At that point only the original fictional Cedar Valley and Harbor Tech samples
were allowlisted for tracking and public game distribution; later scoped cohort
approvals recorded below superseded that initial sample-only scope only for
their exact manifest-pinned files. Do not package the whole local `seasons/`
directory. Milestone 24 must inspect built artifacts, not rely on `.gitignore`
alone.

### Generated statistical outputs approved for Alpha 6 (2026-11-05)

The owner's current explicit Alpha 6 request approves the reviewed 116-team
generated 2007 cohort separately from private imported charts. Its 464 chart files
and 116 generated virtual-cell provenance CSVs are individually pinned in
`release/manifest.json`. They contain generated numerical/semantic statistical
outputs and factual team identifiers, not source play narratives or private PDF
chart copies. Original fictional samples remain CC0 and retain their two rosters.

DATA-073 later rewrote only the field-goal column of these pinned files. Each
column gained one owner-directed `BK -7` and one `F - 7`; in the 2002/2007 files,
numeric zero rows became explicit `NG`. Those rows are gameplay defaults, not
measured source rates; other cells and source scope are unchanged. The
regenerated sample recipe is `sample-teams-v3`.

DATA-075 later added one owner-directed `SOP` and one `BLP` to generated Option
columns that lacked either branch, changing 170 pinned 2002/2007 teams while
preserving source-supported branches. Those rows are gameplay defaults, not
measured historical rates. The change did not alter defense, special-teams or
other play columns, and it does not broaden the approvals above.

The scoped distribution basis relies on SportsDataverse's
[data-release store CC BY 4.0 declaration](https://github.com/sportsdataverse/sportsdataverse-data),
not its software MIT license. Credit SportsDataverse/cfbfastR and the ESPN-source
lineage, link [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), and mark the
classification, inference/pooling and finite-chart transformations as modifications.
The [generated-content notice](../seasons/GENERATED-LICENSE.md) and
[player provenance guide](generated-charts.md) accompany the outputs.

This is not a blanket upstream-content clearance. No rights to source narratives,
private benchmarks, historical rosters, logos or trademarks are asserted or granted,
and no provider, school or publisher endorsement is implied. Generated 2007
Ohio State/Miami outputs are distinct from the private 2002 imported charts; those
originals remain excluded. Do not broaden the exact catalog or copy local source,
reference, cache, save or audit directories.

### Generated 2002 statistical outputs and roster selection (2026-11-17)

The owner explicitly requests adding the selected generated teams to `seasons/`,
committing them and pushing all pending changes upstream. This supplies current
approval for exactly the 55-team calibrated 2002 cohort, not unrelated imports.
`release/manifest.json` individually pins its 275 generated chart/provenance
files and the 110 reviewed roster/source-note files previously approved under
DATA-067. The same DATA-073 field-goal migration refreshed the 2002 pin hashes,
but changed no other chart facts; it did not broaden this approval.

The distribution basis is independently authored statistical transformations
of factual event observations and factual roster names/positions, with original
encoding and source notes licensed only to the extent the project owns those
contributions. This is not a claim to redistribute ESPN expression or source
gamebook pages, and the 2007 SportsDataverse grant does not cover these fresh
2002 inputs. Preserve ESPN/official-source credit and each roster's source notes;
see the [scoped generated-content notice](../seasons/GENERATED-LICENSE.md).

The [U.S. Copyright Office](https://www.copyright.gov/help/faq/faq-protect.html)
distinguishes facts from protected expression. Source-access terms are a separate
question: [Disney's U.S. terms](https://disneytermsofuse.com/english/) cover
ESPN-branded products and contain extraction restrictions. These primary sources
were rechecked on 2026-11-17. This recorded project distribution decision does
not assert a provider license grant or legal clearance of acquisition terms.

Only the selected generated numerical/semantic outputs, virtual-cell provenance,
factual commentary lists and original source notes are included. Raw narratives,
downloaded pages/PDFs, private benchmark/imported charts, logos, biographies,
photos, caches, saves and detailed audits stay excluded. The generated 2002
Ohio State and Miami bundles are independent of the old PDF-imported versions.
Model and source limitations remain disclosed in the
[2002 guide](generated-charts.md#generated-2002-cohort).

## 1972 Big Eight charts and commentary rosters

See the [1972 source credits and distribution scope](generated-charts-1972.md).

## 1984 Big Eight aggregate charts

The 1984 selection covers Colorado, Iowa State, Kansas, Kansas State, Missouri,
Nebraska, Oklahoma and Oklahoma State. The owner approved publication of the
exact 40-file selection on 2026-12-30; `release/manifest.json` pins its 32 chart
files and eight virtual-cell provenance CSVs, and the source and browser
catalogs include them. The generation manifest and neighboring files remain
excluded.
The public-safe source pack
[`tools/chartgen/sources/1984-source-pack.json`](../tools/chartgen/sources/1984-source-pack.json)
records nine Sports Reference conference and school pages captured on
2026-12-28, with HTTPS URLs and SHA-256 digests. Raw historical pages, tables,
extraction reports and detailed audits remain excluded.

The source facts are public team/opponent season aggregates and standings. The
distribution basis is Bowl Bound's independently authored quantization,
supplemental derivation and named special-teams priors, together with factual
team identifiers and public aggregate values. This is not a license grant from
Sports Reference or any school, and it does not assert clearance of
source-access terms. No source expression, downloaded pages, play narratives,
photos, logos, private benchmark charts, saves or detailed audits are included.
These are aggregate approximations, not official charts, and no source
organization, school or publisher endorses them. The pack's missingness list and
the [1984 cohort guide](generated-charts.md#generated-1984-big-eight-cohort)
record the source inconsistencies and modeled limits.
