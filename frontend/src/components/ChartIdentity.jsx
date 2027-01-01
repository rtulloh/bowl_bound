function hasIdentity(identity) {
  return Boolean(
    identity?.home?.team_id && identity?.home?.fingerprint
      && identity?.away?.team_id && identity?.away?.fingerprint,
  )
}

export function ChartIdentitySummary({ home, away, identity }) {
  if (!hasIdentity(identity)) return null
  return (
    <p className="text-center text-xs text-slate-400" data-testid="chart-identity">
      Charts:{' '}
      <code title={`${identity.home.team_id} SHA-256 ${identity.home.fingerprint}`} data-testid="chart-identity-home">
        {identity.home.season} {home} ({identity.home.fingerprint.slice(0, 12)})
      </code>
      {' · '}
      <code title={`${identity.away.team_id} SHA-256 ${identity.away.fingerprint}`} data-testid="chart-identity-away">
        {identity.away.season} {away} ({identity.away.fingerprint.slice(0, 12)})
      </code>
    </p>
  )
}

export function ChartIdentityHeader({ home, away, identity, innerRef }) {
  if (!hasIdentity(identity)) return null
  return (
    <section ref={innerRef} aria-label="Chart identity" className="mb-2 rounded border border-slate-600 bg-slate-900/60 p-2 text-xs" data-testid="play-log-identity">
      <h3 className="font-semibold">Chart identity</h3>
      <p className="break-all font-mono" data-testid="play-log-identity-home">
        Home: {home} ({identity.home.season}) — {identity.home.team_id} — SHA-256 {identity.home.fingerprint}
      </p>
      <p className="break-all font-mono" data-testid="play-log-identity-away">
        Away: {away} ({identity.away.season}) — {identity.away.team_id} — SHA-256 {identity.away.fingerprint}
      </p>
    </section>
  )
}
