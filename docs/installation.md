# Source download and CLI play

[Player guide](README.md) · Next: [How to play](playing.md)

The recommended way to play is the hosted
[**browser edition**](https://rtulloh.github.io/bowl_bound/), which requires no
download or account. Use the source download below when you prefer to play in a
terminal, import your own authorized charts, or work with the engine directly.

Older release tags and their historical assets remain unchanged. Current player
support is the hosted browser edition or the source download and CLI described
below.

The release manifest pins **187 generated teams** across 1972, 1984, 2002 and
2007 plus the two original fictional samples, for **189 playable teams**. The
eight 1984 Big Eight aggregate approximations are included for single games and
cross-season matchups; no verified 1984 schedule template is advertised.
Terminal play uses Python 3.10 or newer and does not require Node.js, a browser,
or a local web server.

## Download the source

Download the repository source from [GitHub](https://github.com/rtulloh/bowl_bound)
by choosing **Code → Download ZIP** and extracting it, or clone it:

```sh
git clone https://github.com/rtulloh/bowl_bound.git
cd bowl_bound
```

Keep the complete checkout: the terminal game reads teams from the checked-out
`seasons/` directory by default. See [Python setup](python-setup.md) for official
Python links and platform-specific environment guidance.

## Set up Python and the CLI

macOS/Linux, from the checkout root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
```

Windows PowerShell, from the checkout root:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Use the explicit environment interpreter so activation and PowerShell execution
policy changes are unnecessary. Internet access is needed only to download the
source and Python packages.

## Run the terminal game

Play against the computer with the fictional sample teams:

```sh
.venv/bin/python -m bowl_bound --play -d medium --compact
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m bowl_bound --play -d medium --compact
```

After setup, `.venv/bin/bowl-bound` on macOS/Linux also runs the same CLI. Use
`--list-teams` to see every available `YEAR/team-id`, or choose teams with
`--home YEAR/id --away YEAR/id`. The full command and control reference is in
[how to play](playing.md).

## Optional chart import

The PDF chart extractor is a separate source-checkout tool. Install the optional
extra with `.venv/bin/python -m pip install -e ".[pdf]"` (or the Windows
equivalent) and follow [importing teams](importing-teams.md). The import tool
does not download charts for you, and extracted historical charts remain private.

## Saves

Terminal play saves private JSON files with `W` or the `save PATH` command and
resumes with `--load PATH`. Keep backups. Loads bind the team edition, metadata
and rules; corrected chart CSV data can resume only when the recorded commands
replay to the same state. Browser saves are separate and follow
[browser saves and seasons](web-game.md).

For common problems, see [troubleshooting](troubleshooting.md) and
[reporting bugs](reporting-bugs.md).
