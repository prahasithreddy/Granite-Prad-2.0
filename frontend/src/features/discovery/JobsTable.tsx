import { Link } from 'react-router-dom';
import type { Job } from '../../types';
import { dateTime } from '../../lib/format';
import { friendlyJobError, jobStageLabel } from '../../lib/labels';
import { Badge, Disclosure, EmptyState, SourceLink } from '../../components/ui';

const JOB_TONE: Record<Job['status'], 'good' | 'amber' | 'bad' | 'neutral'> = {
  succeeded: 'good', running: 'amber', queued: 'neutral', failed: 'bad',
};

export function JobsTable({ jobs }: { jobs: Job[] }) {
  if (!jobs.length) {
    return <EmptyState title="Nothing happening yet">Choose an active product and target markets in Discovery to start finding companies.</EmptyState>;
  }
  return (
    <div className="table-scroll" role="region" aria-label="Discovery activity" tabIndex={0}>
      <table>
        <caption className="sr-only">Search and website-check activity</caption>
        <thead>
          <tr>
            <th scope="col">What's being checked</th>
            <th scope="col">Status</th>
            <th scope="col">Result</th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((job) => (
            <tr key={job.id}>
              <td><JobSource job={job} /></td>
              <td><Badge tone={JOB_TONE[job.status]}>{jobStageLabel(job.status)}</Badge></td>
              <td>
                <div className="cell-stack">
                  {job.error && <p className="job-error">{friendlyJobError(job.error)}</p>}
                  <JobResult job={job} />
                  <Disclosure label="Show technical details">
                    <p className="small muted">Queued {dateTime(job.created_at)} · Started {dateTime(job.started_at)} · Finished {dateTime(job.finished_at)} · {job.attempts} attempt{job.attempts === 1 ? '' : 's'}</p>
                    {job.error && <p className="small muted preserve-lines">{job.error}</p>}
                  </Disclosure>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function JobSource({ job }: { job: Job }) {
  const query = typeof job.payload?.query === 'string' && job.payload.query.trim() ? job.payload.query : null;
  if (job.kind === 'search_product' || !job.url) {
    return <span className="break-word">{query ?? 'Searching for matching companies'}</span>;
  }
  return <SourceLink url={job.url}>{job.url}</SourceLink>;
}

function JobResult({ job }: { job: Job }) {
  if (job.buyer_id) {
    return <Link className="text-link" to={`/buyers/${encodeURIComponent(job.buyer_id)}`}>View buyer</Link>;
  }
  if (job.kind === 'search_product') {
    if (job.status === 'succeeded') return <span className="small muted">Search finished</span>;
    if (job.status === 'failed') return <span className="small muted">Search didn't finish</span>;
    return <span className="small muted">Searching…</span>;
  }
  return <span className="muted small">{job.status === 'failed' || job.status === 'succeeded' ? 'Not added as a buyer' : 'Checking…'}</span>;
}