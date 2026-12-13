import { useState, type CSSProperties } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowRight, Building2, Globe2, Mail, Radar, TrendingUp } from 'lucide-react';
import { Badge, Disclosure, EmptyState, PageHeading, Panel, Remote, SourceLink } from '../../components/ui';
import { api } from '../../lib/api';
import { countries } from '../../lib/format';
import { industryLabel } from '../../lib/industries';
import type { DemandLevel, DemandMetrics, DemandOverviewRow, DemandReport } from '../../types';
import { canEdit, useAuth } from '../auth/context';
import './demand.css';

const POLL_INTERVAL = 8_000;

function levelTone(level: DemandLevel): 'good' | 'amber' | 'bad' | 'neutral' | 'navy' {
  switch (level) {
    case 'High': return 'good';
    case 'Medium': return 'amber';
    case 'Search unavailable': return 'bad';
    case 'Scanning': return 'navy';
    default: return 'neutral';
  }
}

// Matches the backend's buyer_category, which stores the searched term in Title Case.
function categoryFor(term: string) {
  return term.replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function ScoreBar({ metrics }: { metrics: DemandMetrics }) {
  const score = metrics.score ?? 0;
  return (
    <div className="demand-score">
      <div className="demand-bar" role="img" aria-label={metrics.score === null ? 'No score yet' : `Demand score ${score} out of 100`}>
        <span className={`demand-fill ${levelTone(metrics.level)}`} style={{ width: `${metrics.score === null ? 0 : Math.max(score, 3)}%` }} />
      </div>
      <strong>{metrics.score ?? '–'}</strong>
    </div>
  );
}

function LevelBadge({ metrics }: { metrics: DemandMetrics }) {
  return <Badge tone={levelTone(metrics.level)}>{metrics.level}</Badge>;
}

function Reach({ metrics }: { metrics: DemandMetrics }) {
  return (
    <span className="small">
      {metrics.buyers_with_email} email · {metrics.buyers_with_phone} phone
    </span>
  );
}

export function DemandPage() {
  const { session } = useAuth();
  const [selected, setSelected] = useState<string | null>(null);
  const overview = useQuery({
    queryKey: ['demand'],
    queryFn: ({ signal }) => api<DemandOverviewRow[]>('/demand', { signal }),
    refetchInterval: (query) => query.state.data?.some((row) => row.searches_pending > 0) ? POLL_INTERVAL : false,
  });
  const activeId = selected ?? overview.data?.find((row) => row.runs > 0)?.product_id ?? overview.data?.[0]?.product_id;
  const report = useQuery({
    queryKey: ['demand', activeId],
    queryFn: ({ signal }) => api<DemandReport>(`/demand/${encodeURIComponent(activeId!)}`, { signal }),
    enabled: Boolean(activeId),
    refetchInterval: (query) => (query.state.data?.summary.searches_pending ?? 0) > 0 ? POLL_INTERVAL : false,
  });

  return (
    <>
      <PageHeading
        eyebrow="WORKSPACE / MARKET DEMAND"
        title="Where is the demand?"
        description="See which countries and industries show the strongest demand for each of your products, based on companies found and checked on the web."
      />
      <Panel title="Demand by product" description="Choose a product to see its markets and industries. Scores update as discovery runs finish.">
        <Remote query={overview}>
          {(rows) => rows.length ? (
            <div className="table-scroll" role="region" aria-label="Demand by product" tabIndex={0}>
              <table>
                <caption className="sr-only">Demand level for each product</caption>
                <thead>
                  <tr>
                    <th scope="col">Product</th>
                    <th scope="col">Demand</th>
                    <th scope="col">Strongest market</th>
                    <th scope="col">Strongest industry</th>
                    <th scope="col">Relevant companies</th>
                    <th scope="col">Reachable</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.product_id} className={row.product_id === activeId ? 'demand-row-selected' : undefined}>
                      <td>
                        <button className="text-button" type="button" aria-pressed={row.product_id === activeId} onClick={() => setSelected(row.product_id)}>
                          {row.product_name}
                        </button>
                        <p className="small muted">{row.category}{row.status !== 'active' ? ` · ${row.status}` : ''}</p>
                      </td>
                      <td><div className="cell-stack"><ScoreBar metrics={row} /><LevelBadge metrics={row} /></div></td>
                      <td>{row.top_market ?? <span className="muted small">–</span>}</td>
                      <td>{row.top_industry ? industryLabel(row.top_industry.toLowerCase()) : <span className="muted small">–</span>}</td>
                      <td>{row.relevant_companies}</td>
                      <td><Reach metrics={row} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No products yet" action={<Link className="text-link" to="/products">Go to Products</Link>}>
              Add a product with search keywords, then scan markets for demand.
            </EmptyState>
          )}
        </Remote>
      </Panel>
      {activeId && <Remote query={report}>{(data) => <ProductDemand report={data} canScan={canEdit(session?.role)} />}</Remote>}
    </>
  );
}

function ProductDemand({ report, canScan }: { report: DemandReport; canScan: boolean }) {
  const scanLink = `/discovery?product_id=${encodeURIComponent(report.product_id)}`;
  const buyersLink = (params: Record<string, string>) =>
    `/buyers?${new URLSearchParams({ product_id: report.product_id, ...params }).toString()}`;

  if (!report.runs) {
    return (
      <Panel title={report.product_name} description="Not scanned yet">
        <EmptyState
          title="No demand scan for this product yet"
          action={canScan ? <Link className="button primary" to={scanLink}><Radar size={16} aria-hidden="true" />Scan markets for demand</Link> : undefined}
        >
          Choose the countries and industries to check. We search the web for companies that buy, import or resell this product, check their websites, and score demand by market and industry.
        </EmptyState>
      </Panel>
    );
  }

  const { summary } = report;
  const industries = Array.from(new Set(report.matrix.map((cell) => cell.industry)));
  const markets = report.by_country.map((row) => row.country);
  const cell = (country: string, industry: string) => report.matrix.find((item) => item.country === country && item.industry === industry);

  return (
    <section aria-label={`Demand report for ${report.product_name}`}>
      <div className="row-between demand-report-heading">
        <div>
          <p className="eyebrow">DEMAND REPORT</p>
          <h2>{report.product_name}</h2>
          <p className="small muted">{report.runs} scan{report.runs === 1 ? '' : 's'} · {summary.searches} searches · {summary.pages_checked} company websites checked{summary.searches_pending ? ` · ${summary.searches_pending} searches still running` : ''}</p>
        </div>
        {canScan && <Link className="button secondary" to={scanLink}><Radar size={16} aria-hidden="true" />Scan more markets</Link>}
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <div><span>Overall demand</span><TrendingUp size={18} aria-hidden="true" /></div>
          <strong>{summary.score ?? '–'}</strong>
          <p><LevelBadge metrics={summary} /> · {summary.confidence} confidence</p>
        </div>
        <div className="stat-card">
          <div><span>Strongest market</span><Globe2 size={18} aria-hidden="true" /></div>
          <strong className="stat-text">{report.top_market?.label ?? '–'}</strong>
          <p>{report.top_market ? `Score ${report.top_market.score} · ${report.top_market.relevant_companies} relevant companies` : 'No scored market yet'}</p>
        </div>
        <div className="stat-card">
          <div><span>Strongest industry</span><Building2 size={18} aria-hidden="true" /></div>
          <strong className="stat-text">{report.top_industry ? industryLabel(report.top_industry.industry) : '–'}</strong>
          <p>{report.top_industry ? `Score ${report.top_industry.score} · ${report.top_industry.relevant_companies} relevant companies` : 'No scored industry yet'}</p>
        </div>
        <div className="stat-card">
          <div><span>Potential buyers found</span><Mail size={18} aria-hidden="true" /></div>
          <strong>{summary.relevant_companies}</strong>
          <p>{summary.buyers_with_email} with email · {summary.buyers_with_phone} with phone</p>
        </div>
      </div>

      <Panel title="Demand by market" description="Countries ranked by demand score. Open a market to see its buyers and contacts.">
        <div className="table-scroll" role="region" aria-label="Demand by market" tabIndex={0}>
          <table>
            <caption className="sr-only">Demand score for each market</caption>
            <thead>
              <tr>
                <th scope="col">Market</th>
                <th scope="col">Demand score</th>
                <th scope="col">Relevant companies</th>
                <th scope="col">Buying signals</th>
                <th scope="col">Reachable</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {report.by_country.map((row) => (
                <tr key={row.country}>
                  <td><strong>{row.label || countries[row.country] || row.country}</strong><p className="small muted">{row.searches} searches · {row.confidence} confidence</p></td>
                  <td><div className="cell-stack"><ScoreBar metrics={row} /><LevelBadge metrics={row} /></div></td>
                  <td>{row.relevant_companies} <span className="small muted">of {row.pages_checked} checked</span></td>
                  <td>{row.demand_signals}</td>
                  <td><Reach metrics={row} /></td>
                  <td>{row.buyers > 0 && <Link className="text-link" to={buyersLink({ country: row.country })}>View {row.buyers} buyers <ArrowRight size={14} aria-hidden="true" /></Link>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Demand by industry" description="Which kinds of buyers show the most demand for this product.">
        <div className="table-scroll" role="region" aria-label="Demand by industry" tabIndex={0}>
          <table>
            <caption className="sr-only">Demand score for each industry</caption>
            <thead>
              <tr>
                <th scope="col">Industry / buyer type</th>
                <th scope="col">Demand score</th>
                <th scope="col">Relevant companies</th>
                <th scope="col">Buying signals</th>
                <th scope="col">Reachable</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {report.by_industry.map((row) => (
                <tr key={row.industry}>
                  <td><strong>{industryLabel(row.industry)}</strong><p className="small muted">{row.searches} searches · {row.confidence} confidence</p></td>
                  <td><div className="cell-stack"><ScoreBar metrics={row} /><LevelBadge metrics={row} /></div></td>
                  <td>{row.relevant_companies} <span className="small muted">of {row.pages_checked} checked</span></td>
                  <td>{row.demand_signals}</td>
                  <td><Reach metrics={row} /></td>
                  <td>{row.buyers > 0 && row.industry !== 'general' && <Link className="text-link" to={buyersLink({ category: categoryFor(row.industry) })}>View {row.buyers} buyers <ArrowRight size={14} aria-hidden="true" /></Link>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {markets.length > 1 || industries.length > 1 ? (
        <Panel title="Market × industry" description="Demand score for each combination. Darker cells show stronger demand.">
          <div className="table-scroll" role="region" aria-label="Demand by market and industry" tabIndex={0}>
            <table className="demand-matrix">
              <caption className="sr-only">Demand score for each market and industry combination</caption>
              <thead>
                <tr><th scope="col">Market</th>{industries.map((industry) => <th scope="col" key={industry}>{industryLabel(industry)}</th>)}</tr>
              </thead>
              <tbody>
                {markets.map((country) => (
                  <tr key={country}>
                    <th scope="row">{countries[country] || country}</th>
                    {industries.map((industry) => {
                      const item = cell(country, industry);
                      const score = item?.score ?? null;
                      return (
                        <td key={industry} className="demand-cell" style={{ '--heat': score === null ? 0 : Math.max(0.06, score / 100) } as CSSProperties}>
                          <strong>{score ?? '–'}</strong>
                          {item && <span className="small">{item.relevant_companies} co.</span>}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      ) : null}

      <Panel title="Buying signals found" description="Search results that mention the product together with words like import, distributor, wholesale or tender.">
        {report.signal_examples.length ? (
          <ul className="demand-signals">
            {report.signal_examples.map((item) => (
              <li key={item.url}>
                <div className="row-between">
                  <strong className="break-word">{item.title || item.url}</strong>
                  <span className="demand-signal-tags">
                    <Badge tone="navy">{item.signal}</Badge>
                    <Badge>{countries[item.country] || item.country}</Badge>
                    <Badge>{industryLabel(item.industry)}</Badge>
                  </span>
                </div>
                {item.snippet && <p className="small muted">{item.snippet}</p>}
                <div className="demand-signal-links">
                  <SourceLink url={item.url}>Source</SourceLink>
                  {item.buyer_id && <Link className="text-link" to={`/buyers/${encodeURIComponent(item.buyer_id)}`}>Buyer record</Link>}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No buying signals yet">Signals appear when search results describe a company as an importer, distributor, buyer, wholesaler or similar for this product.</EmptyState>
        )}
        <Disclosure label="How the demand score is calculated">
          <p className="small preserve-lines">{report.method}</p>
        </Disclosure>
      </Panel>
    </section>
  );
}
