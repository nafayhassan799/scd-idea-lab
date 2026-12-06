import { useEffect, useState } from 'react';
import { Badge, Notice, PageHeading, PanelHeading, number } from './display.jsx';

const agents = { ideator: 'Ideator', gap_analyst: 'Gap analyst', skeptic: 'Skeptic', critic: 'Critic' };
const sources = { recorded: 'Recorded examples', live: 'Live indexed evidence' };

function Citations({ evidence }) {
  if (!evidence.length) return null;
  return <ul className="discovery-citations">
    {evidence.map((item) => <li key={item.evidence_id}>
      <a href={item.url} target="_blank" rel="noreferrer">{item.source}</a>
      <span>{item.quote}</span>
    </li>)}
  </ul>;
}

export function DiscoverScreen({ api, profile, runId, onRun, openVerdict, goProfile }) {
  const [niche, setNiche] = useState('');
  const [mode, setMode] = useState('recorded');
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState('');
  const [readError, setReadError] = useState('');
  const [snapshot, setSnapshot] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const result = snapshot?.run_id === runId ? snapshot : null;

  useEffect(() => {
    if (!runId) return;
    const controller = new AbortController();
    let timer;
    setReadError('');
    async function refresh() {
      try {
        const discovered = await api(`/discover/${runId}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setSnapshot(discovered);
        if (discovered.status === 'running') timer = setTimeout(refresh, 400);
      } catch (failure) {
        if (!controller.signal.aborted) setReadError(failure.message);
      }
    }
    refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [api, runId, attempt]);

  async function submit(event) {
    event.preventDefault();
    setStarting(true);
    setStartError('');
    try {
      const started = await api('/discover', { method: 'POST', body: { niche, mode } });
      onRun(started.run_id);
    } catch (failure) {
      setStartError(failure.message);
    } finally {
      setStarting(false);
    }
  }

  const searching = starting || result?.status === 'running' || Boolean(runId && !result && !readError);
  return <>
    <PageHeading title="Discover ideas" subtitle="Find ideas that fit your profile and review the evidence behind them." />
    <div className="work-grid">
      <section className="panel" aria-label="Discover search">
        <PanelHeading title="Search for ideas" detail="Leave the niche blank to search across multiple niches." />
        <form className="form-stack" onSubmit={submit}>
          <label>Evidence source <select value={mode} onChange={(event) => setMode(event.target.value)}>
            {Object.entries(sources).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select></label>
          <label>Niche <input placeholder="e.g. Education or developer tools" maxLength={100}
            value={niche} onChange={(event) => setNiche(event.target.value)} /></label>
          <Notice error>{startError}</Notice>
          {profile === null && <div className="notice">Save your profile to run Discover. <button
            type="button" className="text-button" onClick={goProfile}>Set up profile</button></div>}
          <button className="button primary" disabled={!profile || searching}>
            {searching ? 'Finding ideas…' : 'Find ideas'}
          </button>
        </form>
      </section>
      <section className="panel" aria-label="Discover results">
        <PanelHeading title="Ranked ideas" detail={result && sources[result.mode]} action={<Badge value={result?.status} />} />
        <Notice error>{readError}</Notice>
        {readError && <button className="button secondary compact" onClick={() => setAttempt((value) => value + 1)}>Retry loading results</button>}
        {result ? <p className="subtle">{result.summary}</p> :
          !readError && <p className="subtle">{searching ? 'Reviewing niche evidence…' : 'Results will appear after a search.'}</p>}
        {result?.ideas.length > 0 && <ol className="candidate-list" aria-label="Ideas by rank">
          {result.ideas.map((idea) => <li key={idea.run_id}>
            <div className="candidate-heading"><div><h3>{idea.title}</h3><small>{idea.niche}</small></div>
              <Badge value={idea.decision || idea.status} /></div>
            <p>{idea.reason || idea.gap}</p>
            <details><summary>Profile fit & gap evidence</summary>
              <p>{idea.fit}</p><p>{idea.gap}</p><Citations evidence={idea.evidence} />
            </details>
            <div className="candidate-actions">
              <button className="button secondary compact" onClick={() => openVerdict(idea.run_id)}>Open verdict</button>
              {idea.score != null && <small>{number(idea.score)} / 100</small>}
            </div>
          </li>)}
        </ol>}
      </section>
    </div>
    {result?.debate.length > 0 && <section className="panel discovery-debate" aria-label="Discover debate">
      <PanelHeading title="Discover debate" detail="Proposals, cited gaps, and duplicate checks." />
      <ol className="timeline">
        {result.debate.map((step, index) => <li key={`${step.agent}-${step.idea}-${index}`}>
          <span className="step-marker" aria-hidden="true" />
          <div><strong>{agents[step.agent]} · {step.idea}</strong><p>{step.message}</p>
            <Citations evidence={step.evidence} /></div>
        </li>)}
      </ol>
    </section>}
  </>;
}
