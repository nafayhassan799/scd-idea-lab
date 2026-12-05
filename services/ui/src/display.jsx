import { useState } from 'react';

export const dimensions = {
  demand_pain: 'Demand & pain',
  competition: 'Competition',
  differentiation: 'Differentiation',
  feasibility: 'Feasibility',
  risk: 'Risk',
  learning: 'Learning & portfolio value',
};

export const goals = { startup: 'Startup', portfolio: 'Portfolio', course_project: 'Course project' };
export const verdictLabels = {
  GO: 'GO', PIVOT: 'PIVOT', 'NO-GO': 'NO-GO', INSUFFICIENT_EVIDENCE: 'INSUFFICIENT EVIDENCE',
};

export function number(value) {
  return value == null ? '—' : new Intl.NumberFormat('en', { maximumFractionDigits: 2 }).format(value);
}

export function Badge({ value }) {
  if (!value) return null;
  const tone = {
    GO: 'good', STABLE: 'good', completed: 'good', 'NO-GO': 'bad',
    failed: 'bad', fail: 'bad', PIVOT: 'caution', BORDERLINE: 'caution',
    running: 'caution', waiting_clarification: 'caution', waiting_approval: 'caution',
    INSUFFICIENT_EVIDENCE: 'neutral', pass: 'good',
  }[value] || 'neutral';
  return <span className={`badge ${tone}`}>{verdictLabels[value] || value.replaceAll('_', ' ')}</span>;
}

export function Notice({ children, error = false }) {
  if (!children) return null;
  return <p className={`notice ${error ? 'error' : ''}`} role={error ? 'alert' : 'status'}>{children}</p>;
}

export function PageHeading({ title, subtitle, action }) {
  return <header className="page-heading">
    <div><h1>{title}</h1><p>{subtitle}</p></div>
    {action}
  </header>;
}

export function PanelHeading({ title, detail, action }) {
  return <header className="panel-heading">
    <div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>
    {action}
  </header>;
}

export function Brand() {
  return <div className="brand">
    <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
    <div><strong>Idea Lab</strong><small>CS4032 PROJECT</small></div>
  </div>;
}

export function Activity({ runId, snapshot, events, pending, error, retry, openTrace }) {
  const current = events.at(-1);
  const agentLabels = { orchestrator: 'Orchestrator', verdict: 'Verdict Engine', critic: 'Critic', evidence_scout: 'Evidence Scout' };
  const usage = events.findLast((event) => event.recorded_usage)?.recorded_usage;
  const liveUsage = events.findLast((event) => event.live_usage)?.live_usage;
  return <section className="panel activity" aria-label="Run activity">
    <PanelHeading title="Run activity" detail="Agent steps and tool calls" action={<Badge value={snapshot?.status || current?.status} />} />
    {error && <Notice error>{error}</Notice>}
    {!runId && <div className="activity-empty"><span aria-hidden="true" className="pulse-icon">≋</span><p>Activity will appear once you start a run.</p></div>}
    {runId && !current && !error && <p className="subtle">{pending ? 'Connecting to the event stream…' : 'No activity recorded.'}</p>}
    <ol className="timeline" aria-label="Run progress">
      {events.map((event) => <li key={event.sequence}>
        <span className={`step-marker ${event.status}`} aria-hidden="true" />
        <div><strong>{agentLabels[event.agent] || event.agent}</strong><p>{event.message}</p>
          {event.tool && <code>{event.tool}</code>}
          {event.verdict_cache && <p>Verdict cache {event.verdict_cache}</p>}
        </div>
      </li>)}
    </ol>
    {error && runId && <button className="button secondary compact" onClick={retry}>Reconnect</button>}
    <footer className="spend"><span>Run spend</span><strong>{current ? `$${current.spend_usd.toFixed(2)}` : '—'}</strong></footer>
    {usage && <p className="recorded-usage">Recorded search · {usage.pages} pages · {number(usage.tokens)} tokens · {`$${(usage.cost_cents / 100).toFixed(2)} simulated`}</p>}
    {liveUsage && <p className="recorded-usage">Public search · {liveUsage.pages} pages · {liveUsage.steps} steps</p>}
    {runId && openTrace && <button className="text-button trace-link" onClick={() => openTrace(runId)}>View trace</button>}
  </section>;
}

function LiveWhatIf({ choice, apply, applying }) {
  const [audience, setAudience] = useState(choice.live.audience);
  const [feature, setFeature] = useState(choice.live.feature);
  const changed = audience.trim().toLowerCase() !== choice.live.audience.toLowerCase()
    || feature.trim().toLowerCase() !== choice.live.feature.toLowerCase();
  return <form className="form-stack" aria-label="Live scope revision" onSubmit={(event) => {
    event.preventDefault();
    apply({ ...choice, live: { audience: audience.trim(), feature: feature.trim() } });
  }}>
    <p>{choice.description}</p>
    <label>Target audience <input value={audience} onChange={(event) => setAudience(event.target.value)}
      minLength={2} maxLength={96} required /></label>
    <label>Core feature <input value={feature} onChange={(event) => setFeature(event.target.value)}
      minLength={2} maxLength={96} required /></label>
    <button className="button primary compact" disabled={applying || !changed}>
      {applying ? 'Applying…' : 'Apply as next version'}
    </button>
  </form>;
}

export function Verdict({
  run, offer, applying, whatIfError, apply, compare,
  reviews = [], challenge, reviewing, challengeError, openRun,
}) {
  const result = run.result;
  const evidence = new Map(result.evidence.map((item) => [item.evidence_id, item]));
  const viewingLatest = offer?.base_version === run.version && !reviews.some((record) => record.new_run);
  const canApply = viewingLatest && offer.options.length > 0;
  return <section className="panel verdict" aria-label="Verdict">
    <PanelHeading title={run.title} detail={`Idea version ${run.version} · Profile version ${run.profile_version}`}
      action={<button className="button secondary compact" onClick={() => compare(run.run_id)}>Compare this version</button>} />
    {run.idea && <details className="submitted-idea"><summary>Read this idea version</summary><p>{run.idea}</p></details>}
    {run.guidance?.mode === 'live' && result.evidence.length > 0 &&
      <details className="submitted-idea" open><summary>Verified indexed evidence</summary>
        <ul>{result.evidence.map((source) => <li key={source.evidence_id}>
          <a href={source.url} target="_blank" rel="noreferrer">{source.source}</a> · {source.quote}
        </li>)}</ul>
      </details>}
    <div className="verdict-strip">
      <div className="verdict-reason"><div className="badge-group"><Badge value={result.verdict} /><Badge value={result.stability} /></div><p>{result.reason}</p></div>
      <div><span>Weighted score</span><strong>{number(result.score)}{result.score != null && <small> / 100</small>}</strong></div>
      <div><span>Confidence</span><strong>{result.confidence == null ? '—' : `${number(result.confidence * 100)}%`}</strong></div>
    </div>
    <div className="verdict-grid">
      <div>
        <h3>Scores & evidence</h3>
        <Notice error>{challengeError}</Notice>
        {result.scores.map((score) => {
          const record = reviews.find(({ review }) => review.dimension === score.dimension);
          return <section className="score-row" key={score.dimension}>
          <div className="score-heading"><strong>{dimensions[score.dimension]}</strong>
            <span>{score.status === 'scored' ? `${number(score.score)} / 5` : 'Abstained'}</span></div>
          <p>{score.reason}</p>
          <div className="score-meta"><span>Weight {number(result.weights[score.dimension])}%</span>
            {score.evidence_ids?.map((id) => {
              const source = evidence.get(id);
              return source && <a key={id} href={source.url} title={source.quote} target="_blank" rel="noreferrer">{source.source}</a>;
            })}
            {challenge && viewingLatest && score.status === 'scored' && !record && <button
              type="button" className="text-button"
              aria-label={`Challenge ${dimensions[score.dimension]} claim`}
              disabled={Boolean(reviewing)} onClick={() => challenge(score.dimension)}>
              {reviewing === score.dimension ? 'Reviewing…' : 'Challenge'}
            </button>}
          </div>
          {record && <div className={`claim-review ${record.review.outcome}`}>
            <strong>{{ supported: 'Claim defended', unsupported: 'Claim removed', unreviewed: 'Review unavailable' }[record.review.outcome]}</strong>
            <p>{record.review.reason}</p>
            {record.new_run && <button className="button secondary compact" onClick={() => openRun(record.new_run.run_id)}>
              Open revised verdict
            </button>}
          </div>}
        </section>;
        })}
      </div>
      <div className="verdict-aside">
        <h3>Hard gates</h3>
        <ul className="gate-list">
          {result.gates.map((gate) => <li key={gate.gate}>
            <div><strong>{gate.gate}</strong><Badge value={gate.status} /></div><p>{gate.reason}</p>
          </li>)}
        </ul>
        {(canApply || result.what_would_make_go.length > 0 || whatIfError) && <div className="what-if">
          <h3>What-if</h3>
          {canApply ? offer.options.map((choice) => choice.live
            ? <LiveWhatIf key={`${run.run_id}-${choice.change_id}`} choice={choice} apply={apply} applying={applying} />
            : <div key={choice.change_id}>
            <p>{choice.description}</p>
            <button className="button primary compact" disabled={applying} onClick={() => apply(choice)}>
              {applying ? 'Applying…' : 'Apply as next version'}
            </button>
          </div>) : result.what_would_make_go.slice(0, 3).map((option) => <p key={option.dimension}>{option.change}</p>)}
          <Notice error>{whatIfError}</Notice>
        </div>}
        {result.sensitivity.flips.length > 0 && <details className="sensitivity"><summary>What changes the verdict?</summary>
          <ul>{result.sensitivity.flips.map((flip) => <li key={flip.change}>{flip.change} · {verdictLabels[flip.verdict]}</li>)}</ul>
        </details>}
      </div>
    </div>
  </section>;
}
