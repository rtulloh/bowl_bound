// Displays the latest committed engine scoring award; never infers points or plays.
const LABELS = {
  touchdown: 'TOUCHDOWN',
  field_goal: 'FIELD GOAL',
  safety: 'SAFETY',
  pat: 'PAT',
  two_point: 'TWO-POINT',
  conversion_return: 'CONVERSION RETURN',
}

export default function ScoringSpotlight({ event, score, report, onDismiss }) {
  if (!event) return null
  const label = LABELS[event.kind] ?? event.kind
  const description = report?.commentary ?? report?.description
  return (
    <section aria-label="Latest scoring play" aria-live="polite" data-testid="scoring-spotlight"
      className="rounded-lg border-2 border-yellow-400 bg-green-900 px-4 py-3 text-white shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xl font-extrabold tracking-wide" data-testid="scoring-spotlight-score">
          SCORE! {event.team} {score?.home ?? '—'}–{score?.away ?? '—'}
        </p>
        <div className="flex items-center gap-2">
          <p className="rounded bg-yellow-400 px-2 py-1 text-sm font-extrabold text-black" data-testid="scoring-spotlight-kind">
            {label} +{event.points}
          </p>
          {onDismiss && <button type="button" className="play-button px-2 py-1 text-xs" onClick={onDismiss}
            aria-label="Dismiss scoring spotlight" data-testid="scoring-spotlight-dismiss">Dismiss</button>}
        </div>
      </div>
      {description && <p className="mt-1 text-sm text-green-50" data-testid="scoring-spotlight-description">{description}</p>}
    </section>
  )
}
