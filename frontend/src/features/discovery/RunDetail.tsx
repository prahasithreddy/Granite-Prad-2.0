import { Link } from 'react-router-dom';
import { Badge, Disclosure, EmptyState, Panel, SourceLink } from '../../components/ui';
import { countries, dateTime } from '../../lib/format';
import { industryLabel } from '../../lib/industries';
import { candidateStageLabel, candidateStageTone } from '../../lib/labels';
import type { Candidate, DiscoveryRun, RunDetail } from '../../types';
import { JobsTable } from './JobsTable';

export function RunHistory({ runs, selectedId, onSelect }: {
  runs: DiscoveryRun[];
  selectedId?: string;
  onSelect: (id: string) => void;
}) {
  if (!runs.length) {
    return <EmptyState title="No discovery runs yet">Start with an active product and its search keywords. Run history and source-backed candidates will appear here.</EmptyState>;
  }
  return (
    <div className="table-scroll" role="region" aria-label="Discovery run history" tabIndex={0}>
      <table>
        <caption className="sr-only">Product discovery runs; select a run for details</caption>
        <thead>
          <tr><th scope="col">Product / run</th><th scope="col">Target markets</th><th scope="col">Status</th><th scope="col">Searches</th><th scope="col">Started</th></tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id} className={selectedId === run.id ? 'discovery-run-selected' : undefined}>
              <td>
                <button className="text-button" type="button" aria-pressed={selectedId === run.id} onClick={() => onSelect(run.id)}>
                  {run.product_name}
                </button>
              </td>
              <td>
                {run.countries.map((country) => countries[country] || country).join(', ')}
                {run.industries?.length ? <p className="small muted">{run.industries.map(industryLabel).join(' · ')}</p> : null}
              </td>
              <td><Badge tone={run.status === 'completed' ? 'good' : run.status === 'failed' ? 'bad' : 'amber'}>{run.status}</Badge></td>
              <td>{run.counts.searches_done} / {run.counts.searches_total}</td>
              <td>{dateTime(run.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DiscoveryRunDetail({ run }: { run: RunDetail }) {
  const metrics = [
    ['Companies found', run.counts.candidates],
    ['Added as buyers', run.counts.collected],
    ['Not a match', run.counts.rejected],
    ["Couldn't check", run.counts.failed],
    ['Already had these', run.counts.duplicates],
  ] as const;

  return (
    <section aria-label="Selected discovery run">
      <Panel title={`${run.product_name}`} description={`Started ${dateTime(run.created_at)}`} action={<Badge tone={run.status === 'completed' ? 'good' : run.status === 'failed' ? 'bad' : 'amber'}>{run.status}</Badge>}>
        <div className="panel-content form-stack">
          <p className="small muted">
            Searching in {run.countries.map((country) => countries[country] || country).join(', ')}
            {run.industries?.length ? ` · industries: ${run.industries.map(industryLabel).join(', ')}` : ''}
            {' '}· looking for up to {run.max_candidates_per_country} companies per country
          </p>
          <div className="discovery-search-progress">
            <span>Searches completed: {run.counts.searches_done} / {run.counts.searches_total}</span>
            {run.counts.searches_total > 0 && <progress aria-label="Search progress" value={run.counts.searches_done} max={run.counts.searches_total} />}
          </div>
          <dl className="discovery-metrics">
            {metrics.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
          </dl>
          <Disclosure label="Show search terms used">
            <div className="discovery-keywords">
              <h3>Keywords</h3>
              <div className="discovery-tags">{run.keywords.map((keyword, index) => <Badge key={`${index}-${keyword}`}>{keyword}</Badge>)}</div>
            </div>
            {run.queries.length ? (
              <ul className="discovery-query-list">
                {run.queries.map((item, index) => <li key={`${item.country}-${index}`}><Badge>{countries[item.country]}</Badge><span>{item.query}</span></li>)}
              </ul>
            ) : <p className="small muted">No searches reported yet.</p>}
          </Disclosure>
        </div>
      </Panel>

      <Panel title="Companies found" description="These are leads to review — not confirmed buyers.">
        {run.candidates.length ? (
          <ul className="discovery-candidates">
            {run.candidates.map((candidate) => <CandidateCard key={candidate.id} candidate={candidate} />)}
          </ul>
        ) : <EmptyState title="Nothing found yet">The search may still be running or may have found nothing suitable. Check the activity log below.</EmptyState>}
      </Panel>

      <Panel title="Activity log" description="What we searched and checked for this run.">
        <JobsTable jobs={run.jobs} />
      </Panel>
    </section>
  );
}

function CandidateCard({ candidate }: { candidate: Candidate }) {
  return (
    <li className="discovery-candidate">
      <div className="row-between">
        <h3><SourceLink url={candidate.url}>{candidate.title || candidate.url}</SourceLink></h3>
        <Badge tone={candidateStageTone(candidate.status)}>{candidateStageLabel(candidate.status)}</Badge>
      </div>
      <p className="small muted">{countries[candidate.country]}</p>
      {candidate.snippet && <p className="preserve-lines">{candidate.snippet}</p>}
      <Disclosure label="Show why we found this">
        <p className="discovery-reason preserve-lines">{candidate.reason || 'No reason reported by the server.'}</p>
        <div className="small cell-stack break-word">
          <span><strong>Search term: </strong>{candidate.search_query}</span>
          <SourceLink url={candidate.search_url}>Search source</SourceLink>
          <span className="muted">Found: {dateTime(candidate.created_at)}</span>
        </div>
      </Disclosure>
      {candidate.status === 'collected' && candidate.buyer_id && (
        <Link className="text-link" to={`/buyers/${encodeURIComponent(candidate.buyer_id)}`}>Review this buyer</Link>
      )}
    </li>
  );
}