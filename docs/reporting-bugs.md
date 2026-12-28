# Report a bug

Email **[bowlboundsupport@gmail.com](mailto:bowlboundsupport@gmail.com)**.
A short, reproducible report is more useful than a large unreviewed attachment.

## Please include

- A short description of the problem and what you expected instead.
- The **game version**. For the hosted browser edition, include the current
  version from the [release notes](../RELEASE_NOTES.md). For source or CLI play,
  run `.venv/bin/python -c "from bowl_bound import DISPLAY_VERSION; print(DISPLAY_VERSION)"`
  from the source root (Windows:
  `.\.venv\Scripts\python.exe -c "from bowl_bound import DISPLAY_VERSION; print(DISPLAY_VERSION)"`),
  or see [version information](versioning.md).
- Your operating system, processor type and browser if using the browser edition,
  or Python and source/CLI setup if using a source download.
- Steps to reproduce; include control mode/difficulty and the game situation
  (teams, quarter, clock, down/distance) if relevant.
- Relevant **logs**, startup/error messages or screenshots if available. The
  browser Play log and terminal `log` command are useful; persistent logs are
  not automatically written.
- Optionally, a reviewed save from a fictional-team game that reproduces it.

For an import failure, include the game/extractor version, the error message,
page number if reported, and a description of the layout—not the PDF or chart
contents. Reproduce with fictional teams or synthetic material where possible.

## Review before sending

Saves, logs, screenshots and dice/chart audits may reveal private chart values,
team/player information or local filenames. Send only material you have rights
to share. Do **not** attach source PDFs, historic charts or private chart
exports. If a save or log is too large or sensitive, describe the issue with the
fictional samples instead. Do not edit a save to remove fields: that can
invalidate it. Instead omit it or reproduce the issue with the fictional samples.

## Copy this template

```text
To: bowlboundsupport@gmail.com
Subject: Bowl Bound VERSION - short problem description

Game version:
Play mode (hosted browser or source CLI):
Operating system / processor / browser:

Short description:
Expected result:
Actual result / error message:

Steps to reproduce:
1.
2.
3.

Control mode / difficulty / game situation:
Relevant logs or screenshots (optional, reviewed):
Fictional-team save attached (optional):
```

For help, check [troubleshooting](troubleshooting.md) first. Please do not send
repeated large attachments; support may request a smaller, public-safe
reproduction if additional evidence is needed.
