# How to play

[Player guide](README.md) · [Installation](installation.md)

## What kind of game is this?

Bowl Bound is a chart-and-dice college-football strategy game, not an animated
arcade simulation. Choose a team and offensive/defensive calls; the engine
resolves chart results, supplemental procedures, penalties, clock, scores and
team statistics. The web interface shows legal choices and their explanations.
The play result shows the calls, dice, and chart lookups together.

The release catalog includes **187 generated teams** across 1972, 1984, 2002
and 2007 plus **Cedar Valley** and **Harbor Tech**, the original fictional
samples, for **189 playable teams**. The eight 1984 Big Eight aggregate
approximations are included for single games and cross-season matchups; no
verified 1984 schedule template is advertised. Read the
[generation notes and limits](generated-charts.md) before comparing team strength.
You can optionally [import your own authorized charts](importing-teams.md) separately.

The hosted browser edition is recommended for normal play. For terminal play,
download the source and use the CLI as described below.

## Start a web game

1. Open [Bowl Bound in your browser](https://rtulloh.github.io/bowl_bound/), the
   recommended edition.
2. Pick a **Season** and **Team** for each side. The sides are independent, so
   you can play across years or pick the same school from two different years.
   Changing one side's season does not clear the other. Swap exchanges both
   selections; **Use <year> for both teams** appears when the years differ.
   Teams are labeled with their year. Once a season has many teams, the team
   control becomes a search box: typing filters within that season, and
   **Search all seasons** lets you pick a team from another year in one step.
   Then choose Regular season or
   Postseason. The designated home team's season selects the supported
   regulation/overtime profile and applies to both sides. A banner above
   **Start game** summarizes the rules that will apply. If the home season is
   outside the supported range, the banner names the range and Start stays
   disabled until you choose a supported season. If the rules summary cannot be
   loaded, Start stays disabled and a **Retry rules** button re-requests it
   without changing your selections.
   If some team folders could not be read, an **Unavailable teams** note lists
   them by season; they are excluded from selection rather than hidden.
3. Choose Human home / computer away (default), Human away / computer home,
   or Two-sided manual play. Manual mode is local control of both sides,
   not network multiplayer or a concealed-call competitive service.
4. Select Easy, Medium (default), or Hard when playing the computer.
5. Start the game and resolve your offered opening kick/receive decision.
   Computer-owned decisions advance automatically.

Difficulty affects coaching decisions, **never dice odds**. Easy/Medium/Hard
use 0.3/0.5/0.7 situational weighting. Hard uses bounded chart-aware estimates,
not perfect foresight or exact win probabilities.

## Calls and decisions

When attacking, choose one of the offered running/option/passing plays (1–9),
QB Sneak, Razzle-Dazzle, or an available punt, field goal, kneel or other special
action. On Razzle-Dazzle, the defense rolls first, then the offense. The lower
roll chooses who selects an offensive chart result: offense when its roll is
lower or tied, defense when its roll is lower. The offense chooses from its
lower total; the defense may choose from either total. Penalty cells are excluded
unless every available cell is a penalty. The selected result then follows the
normal defensive priority and follow-up rules. A B, QR, QT or Option selection
commits to a gamble: its fresh follow-up roll happens after the choice. The
computer can compare possibilities from the available charts but cannot know
that future result. When defending,
choose an offered formation (A–F). Against the computer, your single selection
submits the call; its simultaneous call is concealed until the result. In
two-sided manual mode, the second of the offensive/defensive selections submits
the play. Selections clear after submission; there is no separate Snap button.

Follow required choices for returns, penalties, interceptions, conversions,
halftime and overtime. Disabled choices include an explanation and cannot be
selected. A touchdown awards six, then a one-point kick or two-point try is
offered as appropriate. Kicks/returns and extra decisions resolve only when
the engine offers them; do not infer a result from an animation or die face.
At a kickoff, the assigned kicker may choose a normal or onside kick; the
onside kick travels 12 yards, and the offensive-dice total determines which
team recovers it.

When offered between scrimmage plays, **ES / Elect a safety** awards two points
to the opponents and gives the conceding team a free kick from its own 20. It
uses no dice and is unavailable during a pending play decision.

The clock advances through engine decisions, not real elapsed time. Standard
play timing applies automatically with your next call; there is no separate
runoff action. Kneel to run down the clock. Timeouts, spikes, and the intentional
delay penalty are one-shot choices; delay is offered only after an eligible
30-second play and adds five yards. Hurry-up mode stays selected until turned off
but applies only where legal. New/loaded games reset Hurry-up mode. When offered, OOB and IB declare
the next scrimmage play's bounds and clear after that play; OOB guarantees a
10-second play. Each costs five yards only when it changes a result, subject to
the rulebook exceptions. The terminal accepts O and I while offered, or
`action bounds:oob` / `action bounds:ib`. Choosing a kick clears the declaration;
it never applies to a punt. Modifier controls wrap on smaller screens.

The **Final** screen shows the final score, team statistics, and scoring summary.
Use **Show complete history** to review the plays from the completed game.
During play, expand Team statistics and the scoring summary to inspect recorded events.
The **Play log** scrolls within its panel and returns to the newest play after each result.
Drag the bottom-right corner to adjust the log height in a wide browser window.
**Show complete history** in Game Controls opens a larger view of the same log.
CLI and web share natural engine-generated play-by-play. Commentary player
names are illustrative labels rather than individual-player statistics.
The included Cedar Valley and Harbor Tech samples have fictional player
rosters; other teams use generic roles unless optional rosters are present.
Names never affect dice, results or player ratings. Pending decisions,
penalties and ambiguous recoveries retain complete factual wording.

## Inspect team charts in the web game

Select **Charts** beside the Game menu to inspect the matchup's actual loaded
offense, defense and special-teams CSV charts. The viewer starts on your controlled team and
opens Defense during defensive play selection. Choose another team or switch
**Offense / Defense / Special Teams / Priority**. Priority is the shared resolution reference;
it keeps your selected team ready when you return to a team chart.

Offense separates Running Plays 1–4, Option 5 and Passing Plays 6–9, with
B/QR/QT beside the main chart on wide screens. Defense shows all six formation
letters beside their five boxed dice totals. Special Teams includes kicks,
returns, field goals and extra points. All 30 rows fit together in wide windows at 1280×1000 or larger.
Smaller windows and phones allow scrolling, with headings kept visible.

Expand **How to read the charts** for separate **Cell colors** and **Result codes**
guides. Green numbers are positive yards, red numbers are negative yards, and
named results such as **QT** (Quarterback trapped) have their own meanings.
Ordinary zeros appear as blank white cells. A marked zero, such as **(0)** or
**0\***, stays visible.
**INC** identifies an incomplete pass in scrimmage charts. Special Teams keeps
its **BLACK** procedure marker and has its own legend; extra points show **GOOD**
or **NG**. Priority markers and out-of-bounds asterisks
remain visible. These are chart entries; the engine still resolves the combined
result and any required follow-up decisions. **How to read Priority** explains
the operations and marked defensive (B) extension.

The play result shows each dice total next to the chart cell it consulted.
For example, `(KO:20→"61" | RT:15→"21")` shows a kickoff lookup at 20 and a
return lookup at 15. The offensive call and any defensive formation appear just above the dice.

Use the bordered **Open in new tab** or **Open in separate window** controls to keep charts beside your
game or on another display. Each view has its own team and chart controls; moving
or resizing the window uses your browser's usual controls. The in-game dialog
closes when a detached view opens, so play can continue. If a separate window is
blocked, use the new-tab link or allow windows for the game. A detached chart
belongs to the current game session; reopen it from your active game if the link
has expired.

In the hosted browser edition (the GitHub Pages build), a new tab runs its
own copy of the game engine and cannot see your running game. The game window
passes the chart sheets to the new tab when you open them, so detached charts
there open without loading the engine and stay readable even if the game window
is closed or reloaded. If a browser link reports that it has no stored chart
copy, open **Charts** once from your active game and use **Open in new tab**
again; the copy is replaced each time you open the charts.

Opening charts does not select a play or advance the game. **Close charts** or
press **Escape** in the in-game viewer to return to your controls.

## Save and resume

In the browser, open **Game → Save game** to download JSON, including during a
pending choice. Keep that file somewhere safe. To resume, use **Load saved game**
on setup or **Game → Load saved game** during play. Select your desired control
mode on setup before loading. Matching team charts must remain available and
unchanged. An invalid load does not replace your current game. Ordinary saves
keep your chosen difficulty and use its current coaching improvements when
loaded. The current CPU can preserve its intended fourth-down field goal before
an expiring half with an offered useful timeout or hurry; it does not change
Bowl Bound clock rules.

There is **no automatic save**. Browser refresh, clearing site data or starting
a new game can lose unsaved progress. Keep backups of saves before upgrading or
changing team files. See [browser saves and seasons](web-game.md) and
[version information](versioning.md).

## Terminal play from a source download

Download the source and set up Python as described in
[source download and CLI play](installation.md), then run
`python -m bowl_bound --play -d medium --compact`. It is solitaire against the
computer. Type the displayed shortcut:
1–9 for offense, A–F for defense; follow labeled choices in other phases.
`?` expands the current legal menu, `/` shows statistics, `log` shows game logs,
and `trace` shows recorded dice/chart evidence without advancing play.

`W` saves to a new local file and prints its path/resume command. `W PATH` uses
a new filename you choose; existing files are not overwritten. Resume using
`--load PATH` without new-game difficulty/seed/team overrides. `T` uses your
team’s offered timeout. Append it to an offensive or defensive call, such as `7T`
or `AT`, to request the timeout after that play. The play is submitted first; the
timeout is used only if the engine offers it afterward. If not, the play still
applies and the terminal says no timeout was used. On Easy only, `Z` toggles the
default-on coaching helper;
there is no browser helper panel. `quit` exits without automatically saving.

## Alpha limitations

This is an early test release, not a complete implementation of every optional
rule. Supported season profiles cover 1940–2023; older rules may permit a final
tie. Advanced kick options, alternate/hybrid timing and certain end-zone
recovery/return-foul branches are unavailable.
Unsupported choices stay disabled rather than guessing a result. The extractor
supports only its documented PDF layout, not arbitrary scans.

Please [report problems](reporting-bugs.md), preferably reproduced with the
fictional samples. Keep your personal charts and detailed chart traces private.


On eligible fourth downs, the browser and CLI display the engine's public
recommendation and field-goal distance. All normal difficulties use the same
policy as their CPU. Guidance does not select a play or change the controls;
choose any enabled legal action. It uses public game facts, with actual kick
results resolved from the team chart after the call.


The Clock controls offer **Use [team] timeout on next play**.
Select your team's request, then choose the play or defensive formation. This
matches the normal CLI `AT` timing intent: spend one timeout and use 10 seconds
only if the resolved play would offer a post-play timeout. An incomplete pass,
interception, other possession change, or any play already taking 10 seconds
or less spends none. **Cancel [team] timeout** removes the request. Remaining
timeouts appear on the scoreboard. Only one side's request can be selected at a time.

The web request stays with that selected play through required decisions and
private save/load, then clears once the play is complete. The CLI suffix
currently cannot retain a request across a required human decision; it reports
that no timeout was offered. Existing post-play Clock choices apply to the
completed play. Old saved next-play reservations retain their original behavior.
Cancel a selected request before choosing the separate combined next-spike
option; the engine withholds that choice while a request is selected.

When a completed play's timing is still pending, the Clock controls explain its
normal time charge. Selecting another play applies that previous charge first;
it does not belong to the newly selected play. If the new play requires a
decision, its selected timeout stays attached to that play until the decision
completes. The result and history show the engine's timeout usage once charged.


Computer coaches use Razzle-Dazzle as an occasional surprise, normally around
one to three times per team in a full game. Recent use reduces its preference;
it is never called merely to reach a minimum. You can still select any legal
Razzle-Dazzle call yourself. Actual results and further required rolls remain
uncertain until the engine resolves them.

The expanded Play history starts with a compact scrolling list. It follows new
plays while you are at the bottom, and preserves your position when you scroll
back. **Show latest plays** returns to the newest entry. **Show complete history**
uses the page's normal scrolling for every recorded entry, including PAT and
combined kickoff/return reports. No reports are removed by switching views.

A computer two-point attempt is announced before you choose its defense. The
attempt announcement stays with the touchdown in Play history. After a two-point
try, review the engine's result and choose **Continue** before the web game
advances to its next automatic action. This review uses no game time or dice.

At halftime, the engine supplies a first-half recap with quarter scores, scoring
events, supported statistics and the second-half kickoff assignment. The browser
waits for **Start second half** before continuing, including a computer kickoff.
The CLI prints the same recap once before its kickoff prompt or automatic kick.
A pending conversion or other required decision finishes before this recap.
Saving and loading preserves whether the recap has already been reviewed.
