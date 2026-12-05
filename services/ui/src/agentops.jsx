import { useEffect, useState } from 'react';
import { Badge, Notice, PageHeading, PanelHeading, dimensions, number, verdictLabels } from './display.jsx';

const verdicts = ['GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE'];
const agents = { verdict: 'Verdict Engine', orchestrator: 'Orchestrator', critic: 'Critic', evidence_scout: 'Evidence Scout' };
const time = new Intl.DateTimeFormat(undefined, { dateStyle: 'short', timeStyle: 'medium' });

function Metrics({ data }) {
  const total = Object.values(data.run_counts).reduce((sum, count) => sum + count, 0);
  const highest = Math.max(1, ...Object.values(data.verdict_counts));
  const counts = [
    ['Validate runs', total],
    ['Completed', data.run_counts.completed || 0],
    ['Actual spend', `$${data.spend.actual_usd.toFixed(2)}`],
    ['Recorded search cost', `$${(data.spend.recorded_cents / 100).toFixed(2)}`],
  ];
  return <>
    <div className="metric-grid">
      {counts.map(([label, value]) => <div className="panel metric-card" key={label}><span>{label}</span><strong>{value}</strong></div>)}
    </div>
    <div className="work-grid">
      <section className="panel">
        <PanelHeading title="Verdict outcomes" />
        <ul className="verdict-bars">{verdicts.map((verdict) => {
          const count = data.verdict_counts[verdict] || 0;
          return <li key={verdict}><span>{verdictLabels[verdict]}</span><strong>{count}</strong>
            <div aria-hidden="true" className="bar-track"><div style={{ width: `${count / highest * 100}%` }} /></div>
          </li>;
        })}</ul>
      </section>
      <section className="panel">
        <PanelHeading title="Budget decisions" />
        <dl className="budget-summary">
          <div><dt>Approved</dt><dd>{data.budget.approved}</dd></div>
          <div><dt>Declined</dt><dd>{data.budget.declined}</dd></div>
          <div><dt>Waiting</dt><dd>{data.budget.waiting}</dd></div>
        </dl>
        <p className="subtle">Verdict cache · {data.verdict_cache_hits} hits · {data.verdict_cache_misses} misses</p>
        <h3 className="latency-heading">Measured agent latency</h3>
        {data.latency.length === 0 ? <p className="subtle">No timed calls yet.</p> :
          <div className="table-scroll"><table className="latency-table">
            <thead><tr><th scope="col">Agent</th><th scope="col">Calls</th><th scope="col">Avg</th><th scope="col">P95</th></tr></thead>
            <tbody>{data.latency.map((entry) => <tr key={entry.agent}>
              <th scope="row">{agents[entry.agent] || entry.agent}</th><td>{entry.calls}</td>
              <td>{number(entry.average_ms)} ms</td><td>{number(entry.p95_ms)} ms</td>
            </tr>)}</tbody>
          </table></div>}
      </section>
    </div>
    {data.corpus_drift && <section className="panel monitor-selector" aria-label="Corpus drift">
      <PanelHeading title="Corpus drift" detail={time.format(new Date(data.corpus_drift.observed_at))} />
      <p>Index {data.corpus_drift.index_revision} · Baseline {data.corpus_drift.baseline_index_revision}</p>
      <p>{data.corpus_drift.critical} critical findings · {data.corpus_drift.warnings} warnings</p>
    </section>}
  </>;
}

function Trace({ trace, replay, result, replaying, error, openVerdict }) {
  return <section className="panel trace-panel" aria-label="Run trace">
    <PanelHeading title={trace.run.title} detail={`Version ${trace.run.version} · ${trace.run.run_id}`}
      action={<Badge value={trace.verdict?.verdict || trace.run.status} />} />
    <div className="button-group trace-actions">
      <button className="button secondary compact" onClick={() => openVerdict(trace.run.run_id)}>Open verdict</button>
      {trace.verdict && <button className="button primary compact" disabled={replaying} onClick={replay}>
        {replaying ? 'Replaying…' : 'Replay verdict'}
      </button>}
    </div>
    <Notice error>{error}</Notice>
    {result && <div className={`replay-result ${result.matches ? 'match' : ''}`} role="status">
      <strong>{result.matches ? 'Replay matches the saved verdict' : 'Replay differs from the saved verdict'}</strong>
      <p>Saved {verdictLabels[result.original.verdict]} ({result.original.rules_version}) · Replayed {verdictLabels[result.replayed.verdict]} ({result.replayed.rules_version}) · {number(result.duration_ms)} ms</p>
      {result.changed_fields.length > 0 && <p>Changed fields include {result.changed_fields.map((field) => field.replaceAll('_', ' ')).join(', ')}.</p>}
    </div>}
    <div className="table-scroll"><table className="trace-table">
      <thead><tr><th scope="col">Time</th><th scope="col">Agent</th><th scope="col">Event</th><th scope="col">Latency</th></tr></thead>
      <tbody>{trace.events.map(({ event, recorded_at: recordedAt }) => <tr key={event.sequence}>
        <td>{recordedAt ? time.format(new Date(recordedAt)) : '—'}</td>
        <td>{agents[event.agent] || event.agent}</td>
        <td><strong>{event.message}</strong>{event.tool && <small>{event.tool}</small>}
          {event.verdict_cache && <small>Verdict cache {event.verdict_cache}</small>}</td>
        <td>{event.duration_ms == null ? '—' : `${number(event.duration_ms)} ms`}</td>
      </tr>)}</tbody>
    </table></div>
    {trace.producer_steps?.length > 0 && <div className="trace-reviews">
      <h3>Service steps</h3>
      <div className="table-scroll"><table className="trace-table">
        <thead><tr><th scope="col">Time</th><th scope="col">Agent</th><th scope="col">Operation</th><th scope="col">Latency</th></tr></thead>
        <tbody>{trace.producer_steps.map((step) => <tr key={step.step_id}>
          <td>{time.format(new Date(step.ts))}</td>
          <td>{agents[step.agent] || step.agent}</td>
          <td><strong>{step.tool}{step.status && ` · ${step.status}`}</strong>
            {[step.model, step.rubric_version, step.prompt_version, step.index_revision, step.budget_status]
              .filter(Boolean).map((detail, index) => <small key={index}>{detail}</small>)}
          </td>
          <td>{step.status === 'reused' ? '—' : `${number(step.latency_ms)} ms`}</td>
        </tr>)}</tbody>
      </table></div>
    </div>}
    {trace.challenges.length > 0 && <div className="trace-reviews">
      <h3>Claim reviews</h3>
      <ul>{trace.challenges.map(({ review, duration_ms: duration }) => <li key={review.dimension}>
        <strong>{dimensions[review.dimension]} · {review.outcome}</strong>
        <p>{review.reason}{duration != null && ` · ${number(duration)} ms`}</p>
      </li>)}</ul>
    </div>}
  </section>;
}

export function AgentOpsScreen({ api, initialRun, openVerdict }) {
  const [metrics, setMetrics] = useState(null);
  const [metricsError, setMetricsError] = useState('');
  const [trace, setTrace] = useState(null);
  const [traceError, setTraceError] = useState('');
  const [selected, setSelected] = useState(initialRun || '');
  const [refreshes, setRefreshes] = useState(0);
  const [replaying, setReplaying] = useState(false);
  const [result, setResult] = useState(null);
  const [replayError, setReplayError] = useState('');
  const runId = selected || metrics?.recent_runs[0]?.run_id;

  useEffect(() => {
    const controller = new AbortController();
    setMetricsError('');
    api('/metrics', { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setMetrics(data); })
      .catch((failure) => { if (!controller.signal.aborted) setMetricsError(failure.message); });
    return () => controller.abort();
  }, [api, refreshes]);

  useEffect(() => {
    if (!runId) return;
    const controller = new AbortController();
    setTraceError('');
    api(`/runs/${runId}/trace`, { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setTrace(data); })
      .catch((failure) => { if (!controller.signal.aborted) setTraceError(failure.message); });
    return () => controller.abort();
  }, [api, runId, refreshes]);

  async function replay() {
    setReplaying(true);
    setReplayError('');
    setResult(null);
    try {
      setResult(await api(`/runs/${runId}/replay`, { method: 'POST' }));
    } catch (failure) {
      setReplayError(failure.message);
    } finally {
      setReplaying(false);
    }
  }

  return <>
    <PageHeading title="AgenticOps" subtitle="Inspect your saved runs, measured timings, and budget decisions."
      action={<button className="button secondary" onClick={() => setRefreshes((value) => value + 1)}>Refresh dashboard</button>} />
    <Notice error>{metricsError}</Notice>
    {!metrics && !metricsError && <Notice>Loading run metrics…</Notice>}
    {metrics && <Metrics data={metrics} />}
    <section className="panel form-panel monitor-selector">
      <PanelHeading title="Inspect a run" />
      {metrics && !runId ? <p className="subtle">Start Validate or Discover to record a trace.</p> :
        <label>Run<select value={runId || ''} disabled={replaying} onChange={(event) => {
          setSelected(event.target.value);
          setReplayError('');
          setResult(null);
        }}>
          {!runId && <option value="">Loading runs…</option>}
          {runId && !metrics?.recent_runs.some((run) => run.run_id === runId) && <option value={runId}>Selected run</option>}
          {metrics?.recent_runs.map((run) => <option key={run.run_id} value={run.run_id}>
            {run.title} · v{run.version} · {new Date(run.created_at).toLocaleDateString()}
          </option>)}
        </select></label>}
      <Notice error>{traceError}</Notice>
    </section>
    {trace && trace.run.run_id === runId && <Trace trace={trace} replay={replay} result={result?.run_id === runId ? result : null}
      replaying={replaying} error={replayError} openVerdict={openVerdict} />}
  </>;
}
