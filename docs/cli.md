# Playing in the terminal

Bowl Bound is solitaire against a computer opponent. The terminal runs directly
over the engine without a browser, API or web dependencies. The opposing call
stays concealed until resolution; there is no two-sided terminal mode.
From the repository root, install the core package (`pip install -e .`) in your
Python 3.10+ environment. The fictional Cedar Valley and Harbor Tech bundles are
included in the checkout; see [sample teams](sample-teams.md) to regenerate them.
Alpha 6 also includes the [116 generated 2007 teams](generated-charts.md); use
`--list-teams` for their exact IDs.

## Start a game

```sh
.venv/bin/python -m bowl_bound --play -d medium --away 2007/harbor-tech --home 2007/cedar-valley --compact
```

After installation, `.venv/bin/bowl-bound` accepts the same arguments. Defaults are
human home / computer away, these two sample teams, and a regular game. Use:

| Option | Purpose |
| --- | --- |
| `--play` | Start interactive play (also the default) |
| `--list-teams` | List readable local season/team IDs, then exit |
| `--seasons PATH` | Team catalog root (default: `seasons` in the working directory) |
| `--home YEAR/slug`, `--away YEAR/slug` | Select installed teams by exact listed ID |
| `--human SIDE` | Control home or away; the computer controls the opponent |
| `-d easy`, `-d medium`, `-d hard` | Conservative (0.3), balanced (0.5, default), aggressive/chart-aware (0.7) coaching; never changes dice odds |
| `--game-type TYPE` | regular or postseason; engine's season-appropriate profile |
| `--compact` | Show legal shortcut keys and default; expand play labels with `?` |
| `--trace` | Show detailed recorded dice and chart consultations after reports |
| `--seed N`, `--coach-seed N` | Separate gameplay and coaching seeds (0 through 2^63−1) |
| `--load PATH` | Resume a private save instead of creating a game |
| `--help` | Show all startup options |

The familiar Paydirt invocation shape is retained, but these are Bowl Bound team
IDs and difficulty levels. No Paydirt installation or private imported charts are needed.
The coach selects from engine-legal controls; see [difficulty and fairness](coaching.md#policy-and-fairness).

### Easy-only coaching helper

Easy displays assistance at offensive/defensive play selection by default. **Z**
toggles it without advancing play. The preference is terminal-local, not saved;
starting or loading a game restores it to on. Medium/Hard have no chart-ranking helper.
Advice is computed once per enabled display, never while switched off. The Z
control remains available during optional runoff/play selection, but not before
the opening kick, during a required decision, or after the game finishes.

On offense it ranks up to three offered plays from plain numeric offensive cells
using exact dice weights. Targets are half the distance rounded up on first down,
70% rounded up on second, full distance on later downs (minimum one yard).
Target rate, positive-gain rate and average yards are conditional on the numeric
cells evaluated. Coverage is their share of all dice outcomes; below 50% is
**limited** and ranks behind supported estimates. Missing/symbolic/annotated cells
are excluded, not zeroed. No defense, priority or secondary procedure is resolved;
these are **not full-engine conversion odds** or confidence intervals.

Separate Situation/Clock tips are heuristics, not new rules. Defensive advice is
situational, not learned CPU tendencies. The existing Enter default is separate
from these chart rankings. No browser helper panel is added.

## Bracketed shortcuts

Type the key shown in brackets. Command words and letter shortcuts are
case-insensitive; file paths and choice IDs must match the values you enter or see
listed. `?` or `help` expands the **current legal menu**, even in compact mode. For
example, an opening choice offers `[R] Receive` and `[K] Kick off`; enter `r`
instead of `choose toss:receive`. Required choices also display numbered shortcuts.

In compact mode, ordinary scrimmage turns show only a shortcut summary:

```text
  OFF: 1-9,Q | P,F,K | W=save | /=stats | ?=help (Default=1/Line Plunge)
```

The keys are filtered to current legal controls; this example is not a universal
menu. Defensive turns currently show the six standard formations (`DEF: A-F`).
Deferred Advanced II and Wild Card calls are not offered. Only your team's controls
appear. Required choices remain labeled so they are actionable without another help
command.

`?` expands a titled, aligned menu: **Running / Option Plays**, **Passing Plays**,
**Situational Plays**, **Special Plays**, **Special Teams**, and **Options**, omitting
groups that have no legal choices. Defensive help shows **Defensive Formation** and
relevant options.
Control labels come from the engine. They identify choices without promising
yardage or changing the rules. Full command suffixes are omitted from play labels.
Type `commands` for explicit command syntax, private save/load instructions and traces.
Without `--compact`, the expanded menu is shown at each turn.

| Key | Bowl Bound play/control, only when offered |
| --- | --- |
| `1` | Line Plunge |
| `2` | Counter |
| `3` | End Reverse |
| `4` | Draw |
| `5` | Option |
| `6` | Screen |
| `7` | Sprint Out |
| `8` | Boot-leg |
| `9` | Drop Back |
| `Q` | QB Sneak (Play 1 box color only) |
| `RZDZ` | Razzle-Dazzle; the lower of two offensive rolls determines who chooses an offensive chart result, offense wins ties |
| `A`–`F` | Engine-labeled chart defense (including `F` Blitz when defending) |
| `P`, `F` | Punt or field goal when choosing an offensive special play |
| `K` | Kick off, elect to kick, or kneel—whichever the current menu offers |
| `H` | Hail Mary when the engine offers it |
| `ES` | Elect a safety when offered; the opponents score two and the conceding team receives a free kick from its own 20 |
| `R` | Receive or return, as labeled in the current decision |
| `TB`, `FC` | Touchback or fair catch when offered |
| `N`, `S`, `D` | Apply an offered hurry, spike, or intentional delay clock choice |
| `T` | Your offered timeout, on offense or defense; append to a call as `7T`, `AT` or `RUNT` |
| `W` | Save immediately to a new private file; `W PATH` selects an explicit new filename |
| `Z` | Toggle Easy-only coaching at play selection (on by default) |

For a Razzle-Dazzle result choice, the terminal explicitly says **pick a desired
outcome**: select the displayed chart result most favorable to your side. The
engine applies the selected result and all ordinary follow-up rules.
No-change choices display `0`, including cells with an out-of-bounds marker;
the underlying marker still applies and remains visible in chart traces. Other
values keep their markers, such as `-4*`. Numbered selectors use a consistent
width (`[ 1]` through `[18]` for eighteen choices), and Razzle-Dazzle command
hints line up in a separate column. Padding does not change the number to enter.

Interception choices show the engine-known interception spot above the menu,
for example `Interception at Beta State own 45. Return result pending.` The spot
is from the intercepting team's perspective. When the catch is in the defender's
own end zone the menu adds **Take a touchback** and names that option in the
context line; Return from there resolves in one step. The scoreboard continues to
show the last committed field state until the play's required decisions finish.
An interception beyond the defending end line is marked nine yards deep for its
return origin. The opposite goal line, end zone and end line stay distinct.
Hail Mary reports retain **Hail Mary / Blank defense** through interception,
end-zone and penalty choices; trace routing still shows the actual table lookups.

During required decisions, numbers select the displayed choices, not scrimmage
plays. Only enabled choices are displayed and numbered consecutively. During optional
clock modifiers, `1`–`9` remain offensive calls. Enter submits a **displayed
default** in human/computer mode (see below); otherwise it does nothing.
When a decision has both a number and mnemonic alias, the number is shown first
for an aligned, easy-to-scan choice column.
Append `T` to an offensive or defensive call (for example, `7T` or `AT`) to use
your timeout after that play when the engine offers it. The call still applies if
the timeout is unavailable; the terminal reports that no timeout was used. An `O`
shown for an overtime offense-first choice is not an onside-kick command. Follow
the current menu, not another phase.

Enter one offensive number or defensive letter from your current menu. Paired
calls such as `1 A` and `snap 1 A` are rejected without advancing the game.

## Scoreboard, commentary and Enter defaults

The summary is one line: quarter/clock, away and home scores with remaining
**timeouts in parentheses**, engine situation/spot, and possession. For example:

```text
Q1 14:50 | Harbor Tech 0 (3) - Cedar Valley 0 (3) | 1st and 10 @ own 32 | Harbor Tech ball
```

Blank lines separate play results and the next summary. The `►` line emphasizes
the engine's own commentary; committed offense/defense labels appear only after
resolution. Unchanged reports returned again by clock modifiers are not repeated;
updated reports still appear, and explicit `log`/`trace` remains available.

Turnover commentary comes from the engine's structured recovery traces and
committed statistics: fumbles identify the fumbler; a single recovery with no
return names the recovering team and recovery spot. Returns show the **final ball
position**, not an invented recovery spot. Committed interceptions are emphasized
with `INTERCEPTED!`; a completed possession change is marked `★ TURNOVER!`.
An offensive fumble recovery is not falsely labeled a possession-changing turnover.

Compact results include `(section:total→cell | ...)` using only actual recorded
trace entries, including recovery and return rolls. For full die faces, labels,
team/chart context and cells, use `trace` or start with `--trace` (which replaces
the short summary with the detailed trace). Inspection does not roll dice.
These diagnostics may contain private chart values; do not publish historical
team captures. No player names, unrecorded rolls or return distances are invented.

`log` uses the same engine-derived commentary. Stored legacy descriptions and
save digests are unchanged, so existing saves remain loadable. The CLI uses an
engine commentary property; it does not interpret chart text or decide turnovers.

During human/computer scrimmage selection, the menu shows
`Default=A/Standard` (or another legal call). **Press Enter to submit it**;
you can always type a different call. Recommendations come from a deterministic
public coaching helper, using down/distance only—no charts, hidden opponent
calls, seeds, or dice. The human convenience policy is separate from the CPU:

- Offense: Line Plunge on first down or 3-or-fewer yards; otherwise Screen up to
  7 yards, Drop Back beyond 7.
- Defense: gaps short yardage at 3-or-fewer; otherwise Standard on first down,
  short prevent on second down or later, long prevent on third/fourth and >7.
- A missing suggested call falls back to the first offered call.

Defaults are scrimmage calls only, not fourth-down special-teams advice. There
is **no Enter default** for required decisions, kickoffs,
computer-owned turns, finished games or paused error recovery. Optional clock
controls do not override the displayed scrimmage default. Inspection never
submits it or advances dice; EOF/Ctrl-C/quit remain exits, not defaults.

Selecting **Kick** at the opening election assigns the kicking team; the kicker
then chooses `K` for a normal kickoff or `O` for an onside kickoff. This applies
to the numbered choice and `choose toss:kick`. At halftime, the opening kicker
receives and the opening receiver kicks; that assigned kicker makes the same
kick-type choice, with no kick/receive election. The computer uses a normal
kickoff by default when it controls the kicker. Choosing Receive does not submit
a human-owned kick. Loading or inspecting a pending human kickoff does not
submit it either.

At halftime, the terminal prints a Paydirt-style box score once before the
second-half kickoff: **HALFTIME STATS** lists each team's Q1, Q2 and total points,
**SCORING SUMMARY** retains the engine's scoring events, and **TEAM STATISTICS**
aligns the away and home values in separate columns. The scheduled kicker and
receiver appear below the boxes. Long team names expand the columns rather than
being truncated. The recap does not add a terminal acknowledgment prompt.

When regulation or overtime ends, the terminal prints the same three boxes:
**FINAL STATS** includes Q1–Q4, each played overtime round and the total;
**SCORING SUMMARY** and **TEAM STATISTICS** cover the complete game. The summary
also appears when a finished save is loaded. Inspection and saving do not repeat
it; loading another game resets the automatic recap for that game.

After the final boxes, a Hard game shows each team's committed offensive and
defensive call counts. Previewed calls are excluded.

## Commands during play

Follow the **currently offered** engine IDs and labels. Choices are not interchangeable
between phases; disabled choices include the engine's reason.
When a penalty is pending, the status explicitly asks the named team for that penalty
decision; accepting an offensive foul can correctly replay the same down.

- `call 1` or bare `1`: select a displayed offensive play against the computer.
- `call A` or bare `a`: select a displayed defense against the computer.
- `choose ID`: resolve a required choice, e.g. `choose toss:receive` when offered.
- `kick KEY`: select a listed kickoff, punt or field-goal action.
- `action KEY`: select a listed engine game action.
- `commands`: read-only full command reference, including saves and traces.
- `status`, `stats` (or `/`), `log`, `trace`, `help` (or `?`): inspect without
  advancing play or consuming dice. `?`/`help` redisplays full current legal controls;
  `trace` shows toss evidence and the latest report.
- `retry`: explicitly resume after a computer error or automatic-turn safety stop.
- `quit` or `exit`: leave without saving automatically. EOF also exits cleanly;
  Ctrl-C exits with status 130. Neither chooses a pending football decision.

Computer-only turns advance at startup and after successful gameplay or loading.
They stop at human decisions. Standard timing is applied with the next action;
there is no separate runoff or Continue action. At a Q1/Q3 boundary, that next
play runs in the new quarter. At halftime or game end, the engine transitions
without running another play.
Use `T` for your team whether attacking or defending; the computer can call its
own legal timeout too. `TO`, `TD`, `TH` and `TA` are not commands.
Hurry/spike belong to the offense only.
The opposing scrimmage call remains concealed until resolution. Inspection and invalid
commands never restart a stopped computer turn; inspect/save, then use `retry`.

## Save and resume privately

Type **`W`** (or `w`) to save immediately. It creates `private-data/saves/` if
needed and writes a new `bowl-bound-TIMESTAMP-RANDOM.json` file with owner-only
permissions. Repeating W creates another file, not an overwrite. The CLI prints
the saved path and a quoted resume command using your current Python interpreter,
human control mode, compact mode and trace flag. The command includes absolute
save and selected `--seasons` paths, including a custom chart directory. Run it
from the desired Bowl Bound checkout. There is no AI
sidecar: the existing save already contains the coaching seed and exact future
dice state. Save does not select a play or resume a paused computer turn.

Default save folders must not be symlinks. Explicit `save PATH` (or `W PATH`)
remains available. For an explicit filename, create an ignored directory once
and choose a **new filename** for each save:

```sh
mkdir -p private-data/saves
```

```text
bb> save "private-data/saves/first game.json"
bb> quit
```

```sh
.venv/bin/python -m bowl_bound --load "private-data/saves/first game.json" --human home --compact
```

Or use `load "private-data/saves/first game.json"` during play. Load keeps the chosen
terminal control mode, validates before replacing the live game, and uses the same
[save codec](saves.md) as the web game, including pending procedures and exact future
dice/coaching. The same team edition, metadata and rules must be installed;
corrected chart CSV data resumes only when its recorded commands replay to the
same state. Loads reject symlinks, nonregular files, oversized saves (over 2 MiB),
and invalid/tampered data.
Do not combine `--load` with new-game team/seed/game-type/difficulty overrides.
Older Easy/Medium/Hard saves retain their tier but use the current coach; legacy
baseline/chart development saves retain their original policies.

Saves are create-only with owner-only file permissions (0600); existing files and
symlinks are never overwritten. A failed write removes its partial new file. There
is no auto-save. Terminal traces can contain chart values, so do not publish saves,
terminal captures or historical team data. Use only fictional samples in shared reports.

## Play-test checklist

1. Run `--list-teams`, launch the sample command, and make the offered opening choice.
2. Select offensive and defensive calls; confirm only your controls appear before
   the snap and both committed calls appear in the result. Try `--human away` too.
3. Inspect `status`, `/`, `log` and `trace`; confirm clocks, scores and pending
   choices do not change. Try an invalid/disabled choice with the same expectation.
4. Try optional timeout/hurry controls and follow kick, conversion, penalty,
   interception/recovery, halftime and overtime choices when offered.
5. Save during a pending choice; resume with the same local team edition and compare the
   next result/dice to the original continuation. Try an existing save filename.
6. Confirm `--human manual` and paired-call commands are rejected. Complete a game
   against the computer and reconcile scoring,
   quarter clocks and statistics; exit from a pending choice without auto-saving.

Report problems with synthetic examples via [GitHub Issues](https://github.com/rtulloh/bowl_bound/issues).

Routine instructions stay out of the terminal play display. Use `?` or `help` to
review legal controls and timeout suffix guidance; required choices and game status
remain visible.

Live reports and play logs display engine-generated
[optional player labels](terminal-play.md) from local rosters. See
[roster lifecycle and privacy](rosters.md) before installing player names.


All normal difficulties also display engine-owned fourth-down guidance when the
human offense can legally choose a kick. This uses the CPU's shared public
policy and shows the public field-goal distance; it does not estimate a team’s
make probability or activate a play. It is independent of the Easy helper and
of Enter's scrimmage-only default. The browser displays the same engine text.


The engine can offer a next-play timeout immediately after kickoff and before
other eligible scrimmage plays. `T` arms/cancels your own modifier when no
post-play timeout choice takes precedence. The displayed engine label states
whether it arms or cancels; the armed status persists through mandatory play
choices and save/load. Explicit offered `action timeout:<side>` controls remain
available alongside optional prior-play clock choices. Arming spends no clock,
dice or budget. The next completed legal play uses 10 seconds and consumes one
timeout. Invalid calls retain the arm; a new game starts unarmed. A `7T`/`AT`
suffix continues to request the completed play's timeout and never arms a future
play when a post-play choice is unavailable.


Cancel an armed timeout before choosing the separate combined next-spike timing
option; the engine withholds that choice while the timeout is armed.
