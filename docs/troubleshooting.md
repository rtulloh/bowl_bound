# Troubleshooting

[Player guide](README.md) · [Report a bug](reporting-bugs.md)

## Browser edition

- **The game does not load or appears stuck:** reload the page. A frozen tab or
  stale service-worker cache can retain an older browser archive after an
  update. Clear site data only after exporting saves you want to keep.
- **A save is missing:** open **Saved games** and check that you are using the
  same browser profile and site origin. Clearing site data can remove browser
  saves; use **Export game** regularly for backups.
- **A detached chart link has no stored copy:** open **Charts** once from the
  active game and use **Open in new tab** again. The game window replaces the
  chart copy each time the viewer opens.
- **A computer turn stopped:** use **Retry computer** if offered. Reloading
  restores the last confirmed checkpoint but discards later unsaved progress.
- **A save is rejected:** use the original unedited export with the same
  unchanged team catalog and a compatible game version. Do not edit hashes or
  JSON fields to bypass validation. An invalid load leaves the current game
  unchanged.
- **A choice is disabled:** read its explanation. Some advanced procedures are
  intentionally unavailable. Follow the currently offered legal controls rather
  than instructions for another game or phase.

## Source download and CLI play

- **Python or a module is not found:** create the virtual environment from the
  source root and invoke its interpreter explicitly as shown in the
  [source download and CLI setup](installation.md) and
  [Python setup guide](python-setup.md).
- **No teams or an imported team is missing:** confirm that you are running from
  the complete source checkout or that `--seasons` points to the library root,
  not a year or team subfolder. Complete the [import steps](importing-teams.md).
  A custom library replaces the bundled catalog; it does not merge it.
- **Unsupported season or PDF:** game profiles cover 1940–2023; the PDF extractor
  accepts only the documented digitally generated layout. Do not replace missing
  cells with zeros or force incompatible charts into the game.
- **A save is rejected:** use the original unedited file with the same unchanged
  team charts and compatible game version. An invalid load leaves the current
  game unchanged.
- **Behavior changed after an update:** keep the previous source download and
  backups of saves; try the same fictional-team situation and include both
  versions in a report.

The game does not create persistent diagnostic log files automatically. You can
copy terminal startup/error output, a relevant Play log excerpt, or a screenshot
of the problem. Detailed chart traces can reveal chart values: review everything
and prefer fictional-team reproductions. Never send source PDFs, private charts
or detailed chart traces without checking their contents.
