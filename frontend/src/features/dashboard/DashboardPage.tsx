import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Compass, ContactRound, Package, Users } from 'lucide-react';
import { Link } from 'react-router-dom';
import { api } from '../../lib/api';
import type { Dashboard } from '../../types';
import { EmptyState, FitBadge, PageHeading, Panel, Remote } from '../../components/ui';
import { countries } from '../../lib/format';
import { JobsTable } from '../discovery/JobsTable';
export function DashboardPage() {
  const query = useQuery({ queryKey: ['dashboard'], queryFn: ({ signal }) => api<Dashboard>('/dashboard', { signal }), refetchInterval: 5_000 });
  return (
    <>
      <PageHeading
        eyebrow="WORKSPACE / OVERVIEW"
        title="The bigger picture."
        description="A grounded view of your buyer pipeline, evidence, and discovery activity."
        action={<Link to="/buyers" className="button secondary">Explore buyers<ArrowRight size={16} /></Link>}
      />
      <Remote query={query}>
        {(data) => (
          <>
            <div className="overview-banner">
              <div>
                <span className="eyebrow">QUALITY OVER QUANTITY</span>
                <h2>Build your next connection on evidence.</h2>
                <p>Review source-backed records before making a decision. Unknowns stay visible.</p>
              </div>
              <div className="banner-art" aria-hidden="true"><span /><span /><span /></div>
            </div>

            <div className="stats-grid">
              {[
                { label: 'Buyer records', value: data.buyers, icon: Users, note: `${data.qualified_buyers} qualified buyers` },
                { label: 'Products', value: data.products, icon: Package, note: 'Configured catalogue records' },
                { label: 'Contacts', value: data.contacts, icon: ContactRound, note: `${data.verified_contacts} confirmed working` },
                { label: 'Pending jobs', value: data.pending_jobs, icon: Compass, note: `${data.failed_jobs} failed jobs` },
              ].map(({ label, value, icon: Icon, note }) => (
                <section className="stat-card" key={label}>
                  <div><span>{label}</span><Icon size={19} aria-hidden="true" /></div>
                  <strong>{value.toLocaleString()}</strong>
                  <p>{note}</p>
                </section>
              ))}
            </div>

            <Panel
              title="Demand & Buyers by Granite Product"
              description="Verified stone buyers and direct contact channels classified by granite variety."
              action={<Link className="text-link" to="/products">Manage catalogue <ArrowRight size={14} /></Link>}
            >
              {data.products_breakdown && data.products_breakdown.length > 0 ? (
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 270px), 1fr))',
                    gap: '16px',
                    padding: '20px 24px 24px',
                    boxSizing: 'border-box'
                  }}
                >
                  {data.products_breakdown.map((item) => (
                    <article
                      key={item.product_id}
                      style={{
                        padding: '18px 20px',
                        borderRadius: '9px',
                        border: '1px solid var(--line, #e2e8f0)',
                        background: '#fafbf9',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '12px',
                        minWidth: 0,
                        overflow: 'hidden',
                        boxSizing: 'border-box'
                      }}
                    >
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', minWidth: 0 }}>
                        <span
                          className="eyebrow"
                          style={{
                            fontSize: '0.66rem',
                            color: '#8a765a',
                            textTransform: 'uppercase',
                            letterSpacing: '0.5px',
                            lineHeight: 1.35,
                            wordBreak: 'break-word',
                            minWidth: 0
                          }}
                        >
                          {item.category || 'Granite Product'}
                        </span>
                        <h3
                          style={{
                            margin: 0,
                            fontSize: '1.02rem',
                            fontWeight: 650,
                            color: 'var(--ink)',
                            lineHeight: 1.3,
                            wordBreak: 'break-word',
                            minWidth: 0
                          }}
                        >
                          {item.product_name}
                        </h3>
                        {item.variety && (
                          <div style={{ marginTop: '4px', display: 'flex', flexWrap: 'wrap', gap: '6px', minWidth: 0 }}>
                            <span
                              className="badge"
                              style={{
                                fontSize: '0.68rem',
                                maxWidth: '100%',
                                overflow: 'hidden',
                                textOverflow: 'ellipsis',
                                whiteSpace: 'nowrap',
                                display: 'inline-flex',
                                alignItems: 'center'
                              }}
                              title={`Variety: ${item.variety}`}
                            >
                              {item.variety}
                            </span>
                          </div>
                        )}
                      </div>

                      <div style={{ display: 'flex', gap: '16px', marginTop: '2px', alignItems: 'baseline', minWidth: 0 }}>
                        <div style={{ minWidth: 0 }}>
                          <strong style={{ fontSize: '1.35rem', fontWeight: 650, display: 'block', color: 'var(--ink)', lineHeight: 1.15 }}>
                            {item.buyers_count}
                          </strong>
                          <span className="small muted" style={{ fontSize: '0.72rem', whiteSpace: 'nowrap' }}>Verified buyers</span>
                        </div>
                        <div style={{ borderLeft: '1px solid #e0e5de', paddingLeft: '16px', minWidth: 0 }}>
                          <strong style={{ fontSize: '1.35rem', fontWeight: 650, display: 'block', color: '#2a6758', lineHeight: 1.15 }}>
                            {item.contacts_count}
                          </strong>
                          <span className="small muted" style={{ fontSize: '0.72rem', whiteSpace: 'nowrap' }}>Direct contacts</span>
                        </div>
                      </div>

                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: '8px',
                          marginTop: 'auto',
                          paddingTop: '12px',
                          borderTop: '1px dashed #e2e6df',
                          minWidth: 0
                        }}
                      >
                        <span className="small muted" style={{ fontWeight: 500, fontSize: '0.75rem', flexShrink: 0 }}>
                          {item.top_countries?.length
                            ? item.top_countries.map((entry) => `${entry.count} ${entry.country}`).join(' · ')
                            : 'No markets yet'}
                        </span>
                        <Link
                          to={`/buyers?product_id=${encodeURIComponent(item.product_id)}`}
                          className="text-link"
                          style={{ fontWeight: 600, fontSize: '0.8rem', whiteSpace: 'nowrap', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
                        >
                          Explore {item.buyers_count} buyers <ArrowRight size={14} />
                        </Link>
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <EmptyState title="No product intelligence yet">
                  Configure active products and run discovery to populate product-wise buyers and contact intelligence.
                </EmptyState>
              )}
            </Panel>

            <div className="grid-two">
              <Panel title="Markets in view" description="Buyer records by country">
                <div className="market-list">
                  {(
                    Object.entries(data.countries || {}).filter(([, count]) => count > 0).length > 0
                      ? Object.entries(data.countries || {})
                          .filter(([, count]) => count > 0)
                          .sort((a, b) => b[1] - a[1])
                          .map(([code]) => code)
                      : []
                  ).map((country) => (
                    <div className="market-row" key={country}>
                      <span className="country-code">{country}</span>
                      <div>
                        <strong>{countries[country] || country}</strong>
                        <span className="muted small">Recorded buyers</span>
                      </div>
                      <strong className="market-count">{data.countries[country] ?? 0}</strong>
                    </div>
                  ))}
                </div>
              </Panel>
              <Panel title="Match quality overview" description="How many buyers fall into each match quality">
                <div className="priority-grid">
                  {(['A', 'B', 'C', 'D'] as const).map((priority) => (
                    <div key={priority}>
                      <FitBadge priority={priority} />
                      <strong>{data.priorities[priority]}</strong>
                    </div>
                  ))}
                </div>
                <p className="panel-note">Not a promise of buying interest — review each buyer before acting.</p>
              </Panel>
            </div>

            <Panel
              title="Recently added buyers"
              description="Start with the source, then assess the fit."
              action={<Link className="text-link" to="/buyers">All buyers <ArrowRight size={14} /></Link>}
            >
              {data.recent_buyers.length ? (
                <div className="recent-buyers">
                  {data.recent_buyers.map((buyer) => (
                    <Link className="recent-buyer" to={`/buyers/${encodeURIComponent(buyer.id)}`} key={buyer.id}>
                      <span className="company-avatar">{buyer.name.slice(0, 1).toUpperCase()}</span>
                      <div>
                        <strong>{buyer.name}</strong>
                        <p>{countries[buyer.country]} · {buyer.buyer_category}</p>
                      </div>
                      <FitBadge priority={buyer.priority} />
                      <ArrowRight size={16} aria-hidden="true" />
                    </Link>
                  ))}
                </div>
              ) : (
                <EmptyState title="Your buyer workspace starts here" action={<Link className="text-link" to="/buyers">Go to buyers <ArrowRight size={14} /></Link>}>
                  Add a buyer with source evidence, or select an active product and target markets in Discovery for automatic company search and collection. No sample records are included.
                </EmptyState>
              )}
            </Panel>

            <Panel
              title="Recent discovery activity"
              description="What your automatic search has been doing."
              action={<Link className="text-link" to="/discovery">View queue <ArrowRight size={14} /></Link>}
            >
              <JobsTable jobs={data.recent_jobs} />
            </Panel>
          </>
        )}
      </Remote>
    </>
  );
}