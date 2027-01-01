# API play commentary and highlights

Every report and `view.log` item includes additive `commentary`: engine-generated
announcer-style text using the game's optional local roster snapshot, or generic
roles if names are missing. CLI and web display the same natural play-by-play.
Kicks preserve their complete engine distance/result details after the call.
Automatic kneels/spikes, pending, unsupported, penalty and ambiguous-recovery
reports retain factual wording; clients must not interpret prose to determine
football results.

When a punt or kickoff awaits a reception decision, `view.pending.kick_landing_from_left`
supplies the ball marker's temporary field coordinate in yards from the drawn
left goal line. `view.state` continues to describe the pre-kick state until the
decision resolves.

`view.state.home_on_left` is the engine-owned presentation Boolean for the
current period: true in odd periods and false in even periods. At each
quarter/period boundary the engine flips it and reflects `attacking`,
`ball_from_left`, `first_down_from_left`, and pending `kick_landing_from_left` /
`pending_ball_from_left` coordinates to the new orientation. Clients draw end
zones, markers and pending spots from those facts; they do not derive quarter
parity or reflect field geometry. The orientation and its derived coordinates
are presentation-only and do not change gameplay.
Each report and `view.log` item also includes additive `highlights`, an array of
engine-classified tags: `interception_pending`, `interception`, `fumble`,
`touchdown`, `conversion`, `breakaway`, and `touchback`. It is empty when the
engine has no highlight. Clients may choose labels and visual styling for these
tags, but must not classify highlights from outcomes, timing, statistics, or
trace details.

`description` and all structured report fields are unchanged. Null reports stay
null. Create/get/action/coached/load responses use the same serialization. Names
are illustrative labels, not player statistics. Phrase selection is stable for
the report number and consumes no randomness. Saves do not contain commentary,
highlights, or rosters. Load may refresh names from current installed rosters.
Commentary and highlights do not change save replay semantics.

For a scrimmage penalty followed by a fumble, the engine completes recovery and
any required return/end-zone choices before exposing the original accept/decline
controls. `pending.decision_outcomes` then contains the known decline field or
scoring result, and the decline label describes it. Pending reports include the
actual recovery rolls in their structured trace. The view's committed field,
score, statistics, clock and log advance only after the original penalty choice.
Clients display these backend facts without predicting recovery or enforcement.
Older saves paused before a fumble's recovery expose a single engine-owned
`fumble:resolve` pending choice first. Selecting it uses the ordinary decision
endpoint; loading and inspecting that pending step consume no new dice. Current
saves use replay profile `bowl-bound-m33-v2`; the JSON schema remains version 1.

## Razzle-Dazzle pending context

A Razzle-Dazzle pending decision includes additive `razzle_context` with the
already declared `defense`, both observed comparison `rolls` (physical black and
white faces), and `free_wildcard` access status. Other pending decisions use null.
These are revealed engine facts, not a future dice source. Choices retain their
unresolved B/QR/QT/Option symbols until selected and rolled; `decision_outcomes`
does not report an exact future result for them. Computer probability estimates
are not serialized. Clients display engine choices and reports without reading
charts or calculating outcome probabilities.

No-change Razzle-Dazzle choices expose `0` in both `label` and
`presentation_value`, even when the underlying cell carries an out-of-bounds
marker. Raw trace cells and gameplay facts retain that marker. Choices also
include nullable `replay_label`, reserved for engine save compatibility; clients
display `label` and the presentation fields. Existing pending saves retain their
original semantic digest and choice IDs.

Pending decisions include nullable `decision_context`, an engine-provided display
string. Interception decisions use it to identify the already-known interception
spot from the intercepting team's perspective, including goal-line or end-zone
locations. It describes the ball before a return; it does not predict the return,
award possession or change the committed `view.state`. CLI and browser display it
beside the choices. This derived context is excluded from save digests.

## Engine-owned play bounds declarations

Regulation views offer `game_actions` with `bounds:oob` and `bounds:ib` only
when a scrimmage play can be selected. Clients submit an offered action through
the game-action endpoint; `view.bounds_declaration` reports the selected value,
and `view.play_modifiers` contains the offered IDs and reasons. The declaration
is mutually exclusive, applies to the next scrimmage play, and is cleared by the
engine after that play. Clients must not apply yardage or clock changes themselves.

Regulation views also provide `defense_name`, `home_timeouts` and `away_timeouts`
as presentation-ready fields. `score.home` and `score.away` remain the explicit
score values. Clients should use these named fields rather than infer the
opposing team or select timeout counts by tuple position; `clock.timeouts` stays
available for compatibility.


Every game response view includes `fourth_down_guidance`, either null or an
engine-owned object containing `action` (`field_goal`, `punt`, or `go`), `label`,
`summary`, `attempt_distance`, `difficulty`, and the declared `aggression`.
Current normal difficulties share the CPU's public policy. Guidance is available
only on an eligible fourth-down scrimmage with a legal kick, for the human offense
(or the current offense in manual mode). Pending mandatory choices, conversions,
overtime and finished games have no guidance. Adapters pass the captured response
view to `SavedGame.fourth_down_guidance`; clients display its text and never compute
kick range, chart probabilities, or the policy. This read-only field consumes no
dice and changes no coaching history, command revision or save contents.


Regulation views add nullable `armed_timeout` (`home`/`away`), semantic boolean
`conditional_timeout`, and the engine's `armed_timeout_label`. The primary web
`game_actions` offer `timeout_after:<side>`: request/cancel an eligible timeout
for the selected next call. Coached responses offer only the human's own side.
Submit the engine ID to the action endpoint. Selection consumes no play, clock,
budget or dice. Mandatory continuations/save/load preserve it. At the final
supported report, use one timeout and 10 seconds only if normal timing would
allow a post-play timeout (more than 10 seconds); otherwise clear it unused.
Unsupported outcomes preserve the intent. No-time plays, tries and period
boundaries do not invent a charge. Clients never compute this eligibility.

Legacy `timeout:<side>` remains an unconditional next-play reservation with its
original replay/API semantics and menus; current browser controls prefer the
new conditional action when offered. Actual spent timeouts still record
`timeout:<side>` plus 10 seconds in `timing_log`. Existing
`clock:timeout:<side>` decisions retain their completed-play meaning. Overtime's
legacy action retains its immediate budget rule and has no conditional intent.
The new semantic flag is hashed when true; its false default and view-only
conditional action offers are omitted when validating legacy save digests.

Regulation `clock_timing_label` explains a completed play's still-pending normal
charge. It is engine-generated presentation and excluded from semantic save
digests. Response reports/log entries add nullable `timing_label`, generated from
the captured regulation view's recorded timeout charge. Pending reports do not
claim a timeout was consumed. Clients display these labels without deriving
timing or joining chart results. Old command and replay semantics remain strict.


Regulation views include engine-owned Boolean `normal_timing_ends_period`. It
is true only while a completed play awaits its default time charge and that
charge would expire the current quarter. It predicts no future play result and
spends no time, budget or dice. Current coaching uses it at the existing clock
choice boundary to preserve an eligible public-policy field goal before Q2/Q4
expiration. Clients pass through this fact and never calculate timing semantics.
The derived field is excluded from legacy semantic save digests; actual clocks,
commands and rolls remain strictly validated.

Regulation views may include `review`: an engine-authored `kind`, `title`, ordered
`lines`, and acknowledgment `action`. Adapters show these facts and hold automatic
presentation until `/action` receives the offered `review:continue`. The action
changes no football state, clock, dice, scoring or statistics. Existing direct
football commands remain valid for older adapters and dismiss the previous
review. Report `announcements` retain ordered engine commentary alongside the
original report; they are not additional plays. Neither field enters coaching
observations or football semantic integrity. Acknowledgments remain journaled.

## Read-only chart book

Every save-backed game view includes a presentation-only `chart_identity` object:
`home` and `away` each carry the frozen canonical `team_id` (season/slug), the
integer `season`, and the 64-character SHA-256 `fingerprint` of the installed chart
set. Values come from the save envelope, survive save/load and are recomputed from
the loaded teams; they are excluded from the semantic save digest so legacy saves
stay loadable. Direct in-memory drives without a save envelope expose `null`, and
clients must not invent identities.

`GET /api/games/{game_id}/charts?side=home|away` returns the engine-authored
chart book for one of the game's frozen matchup teams. `side` is required and
restricted to `home` or `away`; no file paths or arbitrary team IDs are accepted.
Unknown games return 404 and invalid sides return 422. The endpoint is available
in manual and coached games without submitting a call or preparing a turn.

The response contains `team`, `season`, explanatory `note`, `offense` and
`defense` and `special_teams` tables, a color `legend`, `symbols`, `formations` and a shared
`priority` reference. Each table has
`key`, `title`, `roll_label`, `columns` (`key`, `label`) and ordered `rows`
(`label`, `description`, `cells`, nullable `dice_label`). Columns may additionally
provide separate `number`/`name` labels. Tables provide explicit `column_groups`
and `row_groups` (`key`, `label`, `start`, `count`, `separate`), nullable
`group_label`/`roll_description`, and optional table-specific `legend`/`symbols`.
These are presentation facts, not new rules. Cells contain display `label`, normalized
`color` and accessible `description`. Offense has 30 rows and 12 columns
(plays 1–9 plus B/QR/QT); defense has 30 rows (A–F, totals 1–5) and nine columns.
Special Teams has 30 rows and seven columns: kickoff, kickoff return, punt,
punt return, interception return, field goal and extra point. The six distances
come directly from normalized special-team cells; extra points come from loaded
PAT outcomes. Its BLACK marker retains its special-team meaning instead of
being presented as an incomplete pass. The frontend uses supplied formation
groups and running/Option/passing bands without parsing combined labels.
Color categories are red/green/white/black/yellow, with `unclassified` for facts
without a normalized color. The client displays these facts without interpreting
CSV strings or resolving football. Source provenance and private paths are omitted.
Ordinary zero-yard and no-adjustment cells on scrimmage charts have an empty
display label, white color and an accessible description. Priority and bounds
marks remain visible.

`priority` contains a `table` in the same display format, its explanatory `note`,
a `legend` of operation labels/descriptions, and ordered exception `notes`.
The first 13 columns reproduce the ordinary printed reference; the marked 14th
column displays the approved defensive `(B)` extension. Its 12 rows group
equivalent offensive facts. Every operation is derived with the engine's pure
resolver, without dice or a second behavioral matrix. It is identical for both
sides; the team tables remain the selected game's frozen loaded CSV charts.

The browser also supports `/?charts=<game_id>&side=home|away&view=offense|defense|special_teams|priority`
as a read-only chart-view shell, using this same endpoint for both matchup
teams. It does not mount game setup or submit commands. Unknown/expired games
show recovery controls rather than creating a replacement match.

Reads do not alter revision, pending decisions, coaching state, dice, clock,
statistics or the save journal, and do not reveal a selected computer call.


## Season manager

`GET /api/seasons/templates` lists historical schedules playable with the team
catalog and supplies contemporary conference memberships. `POST /api/seasons`
creates a versioned snapshot from a historical template ID or a custom team
list and fixtures. Each custom team uses its normal catalog ID. Each fixture
specifies the week, home and away IDs, and whether the meeting counts toward a
conference record.

`POST /api/seasons/summary` accepts a snapshot and reconstructs standings,
rankings, and aggregate statistics. The browser keeps snapshots and fixture
checkpoints in its local IndexedDB. The engine registry remains in memory.

`POST /api/games/{game_id}/season-result` accepts the snapshot, fixture ID, and
the durable local game ID. The URL identifies the live engine session. The
engine checks that the game is finalized and the chart editions match the
fixture, then records its scores and statistics. Repeating this operation with
the same result returns the same totals. `POST /api/seasons/remove-result`
takes the same ledger identifiers and removes the accepted result so the
fixture can be played again.
