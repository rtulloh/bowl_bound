# Bowl Bound

An independent, unofficial computer adaptation of the Bowl Bound college-football
board game. Call plays against a computer opponent or control both teams.

## Play in your browser

**[Play Bowl Bound](https://rtulloh.github.io/bowl_bound/)**. This is the
recommended way to play: open the game in your browser and choose your teams and
control mode. No download or account is required. The game may take a moment to
load the engine and team charts.

Play full games with team statistics, save and resume, and three computer
coaching difficulties. Medium is the default. Difficulty changes coaching
decisions without changing the dice odds. Saves are stored in your browser
profile. Use **Saved games** to export a backup or resume a game.

**[Try the season playtest](https://rtulloh.github.io/bowl_bound/season-playtest/)**.
Select **Seasons** to create a schedule, play fixtures, and review standings,
rankings, and team statistics.

- [How to play](docs/playing.md)
- [Browser saves and season controls](docs/web-game.md)
- [Player guide](docs/README.md) and [reporting bugs](docs/reporting-bugs.md)

## Source download and CLI play

For terminal play, download the repository source from
[GitHub](https://github.com/rtulloh/bowl_bound) or clone it, then follow the
[source and CLI setup](docs/installation.md). The source includes the generated
teams and fictional samples and runs the engine directly in your terminal:

```sh
python -m pip install -e .
python -m bowl_bound --play -d medium --compact
```

See [how to play](docs/playing.md), [Python setup](docs/python-setup.md), and the
[release notes](RELEASE_NOTES.md) for version details.

Older release tags and their historical assets remain unchanged. Current player
support is the hosted browser edition or a source download with CLI play.

## License and support

Original code/documentation: [MIT](LICENSE). Original fictional sample charts:
[CC0-1.0](seasons/SAMPLE-LICENSE.md). Generated statistical charts:
[CC BY 4.0](seasons/GENERATED-LICENSE.md). See [third-party notices](docs/THIRD_PARTY_NOTICES.md).
The code license does not grant rights to third-party game text, charts or names,
and no publisher affiliation or endorsement is implied.

Bug reports: **bowlboundsupport@gmail.com**. Include a short description, the
game version, reproduction steps, and relevant logs if available. Review
attachments first; do not send private charts, source PDFs, credentials or
personal information. The reporting guide includes a ready-to-copy template.
