import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Compass, RefreshCw } from 'lucide-react';
import { Badge, Disclosure, PageHeading, Panel, Remote, SourceLink } from '../../components/ui';
import { api } from '../../lib/api';
import type { DiscoveryProvider, DiscoveryRun, Job, Product, RunDetail } from '../../types';
import { canEdit, useAuth } from '../auth/context';
import { DiscoveryForm } from './DiscoveryForm';
import { JobsTable } from './JobsTable';
import { DiscoveryRunDetail, RunHistory } from './RunDetail';
import './discovery.css';

const POLL_INTERVAL = 5_000;

export function DiscoveryPage() {
  const { session } = useAuth();
  const client = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const products = useQuery({
    queryKey: ['products'],
    queryFn: ({ signal }) => api<Product[]>('/products', { signal }),
    enabled: canEdit(session?.role),
  });
  const provider = useQuery({
    queryKey: ['discovery', 'provider'],
    queryFn: ({ signal }) => api<DiscoveryProvider>('/discovery/provider', { signal }),
    refetchInterval: POLL_INTERVAL,
  });
  const runs = useQuery({
    queryKey: ['discovery', 'runs'],
    queryFn: ({ signal }) => api<DiscoveryRun[]>('/discovery/runs', { signal }),
    refetchInterval: POLL_INTERVAL,
  });
  const activeId = selectedId ?? runs.data?.[0]?.id;
  const detail = useQuery({
    queryKey: ['discovery', 'runs', activeId],
    queryFn: ({ signal }) => api<RunDetail>(`/discovery/runs/${encodeURIComponent(activeId!)}`, { signal }),
    enabled: Boolean(activeId),
    refetchInterval: POLL_INTERVAL,
  });
  const jobs = useQuery({
    queryKey: ['jobs'],
    queryFn: ({ signal }) => api<Job[]>('/jobs', { signal }),
    refetchInterval: POLL_INTERVAL,
  });

  function selectCreatedRun(run: RunDetail) {
    client.setQueryData(['discovery', 'runs', run.id], run);
    setSelectedId(run.id);
  }

  return (
    <>
      <PageHeading
        eyebrow="WORKSPACE / DISCOVERY"
        title="From product to possibility."
        description="Choose any product, the markets and the industries to search. We find matching companies, check their websites and collect published contact details automatically."
      />
      <div className="discovery-intro">
        <div className="intro-icon"><Compass size={27} aria-hidden="true" /></div>
        <div>
          <h2>Search automatically. Review before you reach out.</h2>
          <p>You never need to supply a company website — we find candidates for you. These are leads to review, not confirmed buyers.</p>
          <p>Some websites block automatic checking; when that happens we skip them rather than force our way in, so results may be incomplete.</p>
        </div>
      </div>

      <Panel title="Company search status" description="Is search available right now?">
        <Remote query={provider}>{(data) => <ProviderStatus provider={data} />}</Remote>
      </Panel>

      {canEdit(session?.role) ? (
        <Panel title="Find companies" description="Pick one product, any number of countries and the buyer industries to target. We handle the rest.">
          <Remote query={products}>
            {(data) => (
              <DiscoveryForm
                products={data.filter((product) => product.status === 'active')}
                providerEnabled={provider.data?.enabled === true && !provider.isError}
                onCreated={selectCreatedRun}
              />
            )}
          </Remote>
        </Panel>
      ) : (
        <p className="notice subtle">Read-only access: review runs and sources below. An administrator or analyst can start discovery.</p>
      )}

      <Panel title="Recent searches" description="Select one to see what was found. Updates every few seconds.">
        <Remote query={runs}>
          {(data) => <RunHistory runs={data} selectedId={activeId} onSelect={setSelectedId} />}
        </Remote>
      </Panel>

      {activeId && <Remote query={detail}>{(data) => <DiscoveryRunDetail run={data} />}</Remote>}

      <Panel
        title="Activity log"
        description="What's currently being checked, in the background. Updates every few seconds."
        action={(
          <button className="button secondary small-button" type="button" disabled={jobs.isFetching} onClick={() => { void jobs.refetch(); }}>
            <RefreshCw size={14} aria-hidden="true" className={jobs.isFetching ? 'spin' : undefined} />
            Refresh
          </button>
        )}
      >
        <Remote query={jobs}>{(data) => <JobsTable jobs={data} />}</Remote>
      </Panel>
    </>
  );
}

function ProviderStatus({ provider }: { provider: DiscoveryProvider }) {
  return (
    <div className="panel-content form-stack">
      <div className="row-between">
        <div className="cell-stack">
          <strong>{provider.enabled ? 'Search is online' : 'Search is turned off'}</strong>
          <span className="small muted">Free public search · No account or paid access needed</span>
        </div>
        <Badge tone={provider.enabled ? 'good' : 'bad'}>{provider.enabled ? 'Online' : 'Disabled'}</Badge>
      </div>
      {!provider.enabled && <p className="notice" role="alert">Search is turned off. New searches can't be started right now.</p>}
      {provider.worker_status === 'offline' ? (
        <p className="notice" role="alert">The background helper isn't running, so searches won't make progress until it starts.</p>
      ) : (
        <p className="small muted">Everything looks good · some websites may still block a check.</p>
      )}
      <Disclosure label="Show technical details">
        <p className="small preserve-lines">{provider.limitations}</p>
        <SourceLink url={provider.terms_url}>Provider terms</SourceLink>
      </Disclosure>
    </div>
  );
}